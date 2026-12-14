import { IAppOption } from "../../app";
import {
  IngredientSuggestItem,
  listScienceArticles,
  recommendByIngredients,
  recommendByScene,
  ScienceArticleSummary,
  suggestIngredients,
} from "../../services/api";
import { ensureLogin, fetchMe, getCachedQuota, getCachedUser, setCachedQuota } from "../../services/auth";
import { ALLERGEN_LABEL_MAP, ERR_CODES } from "../../services/config";
import { isApiError } from "../../services/request";
import { trackEvent } from "../../services/tracker";

const TIME_OPTIONS = [
  { label: "15分钟", value: 15 },
  { label: "30分钟", value: 30 },
  { label: "45分钟", value: 45 },
  { label: "不限", value: 0 },
];

const SERVING_OPTIONS = [1, 2, 3, 4, 5];

const STOVE_OPTIONS = [
  { label: "双灶", value: 2 },
  { label: "单灶", value: 1 },
  { label: "仅电饭煲", value: 0 },
];

Page({
  data: {
    selectedIngredients: [] as IngredientSuggestItem[],
    quickPills: [] as IngredientSuggestItem[],
    assumeCommonPantry: true,
    servings: 2,
    maxMinutes: 30,
    stoveCount: 2,
    allergenTags: [] as string[],
    allergenDisplay: "无",
    quotaRemaining: 3 as number | null,
    submitting: false,
    timeOptions: TIME_OPTIONS,
    servingOptions: SERVING_OPTIONS,
    stoveOptions: STOVE_OPTIONS,
    spotlightArticle: null as ScienceArticleSummary | null,
  },

  onLoad() {
    this.bootstrapData();
  },

  onShow() {
    const user = getCachedUser();
    const quota = getCachedQuota();
    if (user) {
      const labels = (user.allergen_tags || []).map((t) => ALLERGEN_LABEL_MAP[t] || t);
      this.setData({
        allergenTags: user.allergen_tags || [],
        allergenDisplay: labels.length > 0 ? labels.join("、") : "未设置忌口",
      });
    }
    this.setData({
      quotaRemaining: quota.ai_meal_recommend,
    });

    fetchMe()
      .then((me) => {
        const labels = (me.user.allergen_tags || []).map((t) => ALLERGEN_LABEL_MAP[t] || t);
        this.setData({
          allergenTags: me.user.allergen_tags || [],
          allergenDisplay: labels.length > 0 ? labels.join("、") : "未设置忌口",
          quotaRemaining: me.daily_quota_remaining.ai_meal_recommend,
        });
      })
      .catch(() => {
        // Keep cached quota when offline
      });

    const app = getApp<IAppOption>();
    const pending = app.globalData.pendingHomeIngredient;
    if (pending) {
      app.globalData.pendingHomeIngredient = null;
      const exists = this.data.selectedIngredients.some((i) => i.id === pending.id);
      if (!exists && this.data.selectedIngredients.length < 12) {
        this.setData({
          selectedIngredients: [...this.data.selectedIngredients, pending],
        });
      }
    }
  },

  async bootstrapData() {
    try {
      const user = await ensureLogin();
      const labels = (user.allergen_tags || []).map((t) => ALLERGEN_LABEL_MAP[t] || t);
      this.setData({
        servings: user.default_servings || 2,
        stoveCount: user.default_stove_count ?? 2,
        allergenTags: user.allergen_tags || [],
        allergenDisplay: labels.length > 0 ? labels.join("、") : "未设置忌口",
      });
    } catch {
      // Allow browsing ingredients even if backend offline
    }

    try {
      const sug = await suggestIngredients("", "", 20);
      this.setData({ quickPills: sug.quick_pills || sug.items.slice(0, 12) });
    } catch {
      // Ignore network failure at startup
    }

    try {
      const sci = await listScienceArticles("", 1, 1);
      if (sci.items && sci.items.length > 0) {
        this.setData({ spotlightArticle: sci.items[0] });
      }
    } catch {
      // Ignore
    }
  },

  onIngredientsChange(e: WechatMiniprogram.CustomEvent<{ selected: IngredientSuggestItem[] }>) {
    this.setData({ selectedIngredients: e.detail.selected || [] });
  },

  onTogglePantry() {
    this.setData({ assumeCommonPantry: !this.data.assumeCommonPantry });
  },

  onSelectServings(e: WechatMiniprogram.BaseEvent) {
    this.setData({ servings: Number(e.currentTarget.dataset.val) });
  },

  onSelectMaxMinutes(e: WechatMiniprogram.BaseEvent) {
    this.setData({ maxMinutes: Number(e.currentTarget.dataset.val) });
  },

  onSelectStove(e: WechatMiniprogram.BaseEvent) {
    this.setData({ stoveCount: Number(e.currentTarget.dataset.val) });
  },

  onGoAllergenSettings() {
    wx.switchTab({ url: "/pages/family/family" });
  },

  async onSubmitRecommend(useRuleOnly = false) {
    const selected = this.data.selectedIngredients;
    if (selected.length === 0) {
      wx.showToast({ title: "请至少选择 1 种家里有的食材", icon: "none" });
      return;
    }
    if (this.data.submitting) return;

    this.setData({ submitting: true });
    wx.showLoading({
      title: useRuleOnly ? "匹配经典方案..." : "小方思考搭配中...",
      mask: true,
    });
    trackEvent("recommend_submit", {
      ingredient_count: selected.length,
      use_rule_only: Boolean(useRuleOnly),
    });

    try {
      await ensureLogin();
      const res = await recommendByIngredients({
        ingredient_ids: selected.map((i) => i.id),
        servings: this.data.servings,
        max_minutes: this.data.maxMinutes > 0 ? this.data.maxMinutes : null,
        stove_count: this.data.stoveCount,
        assume_common_pantry: this.data.assumeCommonPantry,
        use_rule_only: Boolean(useRuleOnly),
      });

      setCachedQuota({ ai_meal_recommend: res.quota_remaining });
      this.setData({ quotaRemaining: res.quota_remaining, submitting: false });
      wx.hideLoading();

      const app = getApp<IAppOption>();
      app.globalData.latestRecommendResult = res;

      trackEvent("recommend_result_shown", {
        meal_plan_id: res.meal_plan_id,
        degraded: res.degraded,
        cache_hit: res.cache_hit,
      });

      wx.navigateTo({ url: "/pages/recommend-result/recommend-result" });
    } catch (err) {
      this.setData({ submitting: false });
      wx.hideLoading();
      if (isApiError(err)) {
        if (err.code === ERR_CODES.ALLERGEN_CONFLICT) {
          wx.showModal({
            title: "过敏原安全提示",
            content: err.message,
            confirmText: "去调整忌口",
            cancelText: "我再改食材",
            success(modalRes) {
              if (modalRes.confirm) {
                wx.switchTab({ url: "/pages/family/family" });
              }
            },
          });
        } else if (err.code === ERR_CODES.QUOTA_EXCEEDED) {
          setCachedQuota({ ai_meal_recommend: 0 });
          this.setData({ quotaRemaining: 0 });
          wx.showModal({
            title: "今日 AI 次数已用完",
            content: "明日 0 点恢复。您仍可立即切换不限次数的「基础规则推荐」查看方案！",
            confirmText: "用规则推荐",
            cancelText: "取消",
            success: (modalRes) => {
              if (modalRes.confirm) {
                this.onSubmitRecommend(true);
              }
            },
          });
        } else {
          wx.showToast({ title: err.message || "推荐失败，请重试", icon: "none" });
        }
      } else {
        wx.showToast({ title: "网络异常，请检查后端服务", icon: "none" });
      }
    }
  },

  onTapSubmitBtn() {
    this.onSubmitRecommend(false);
  },

  onTapRuleRecommend() {
    this.onSubmitRecommend(true);
  },

  onGoScene() {
    wx.navigateTo({ url: "/subpackages/scene/pages/index/index" });
  },

  async onGoDemoSchedule() {
    wx.showLoading({ title: "加载示例动线..." });
    try {
      await ensureLogin();
      const scene = await recommendByScene({ scene_code: "dinner_30m", servings: this.data.servings });
      const app = getApp<IAppOption>();
      app.globalData.pendingScheduleData = {
        mealPlanId: scene.meal_plan_id,
        planKey: "direct_make",
        recipeIds: scene.recipes.map((r) => r.recipe_id),
        stoveCount: this.data.stoveCount || 2,
        hasRiceCooker: true,
      };
      wx.hideLoading();
      wx.navigateTo({ url: "/pages/cooking-schedule/cooking-schedule" });
    } catch {
      wx.hideLoading();
      wx.showToast({ title: "请先启动本地后端服务", icon: "none" });
    }
  },

  onGoLibraryScience() {
    wx.switchTab({ url: "/pages/library/library" });
  },

  onGoTools() {
    wx.navigateTo({ url: "/subpackages/tools/pages/index/index" });
  },

  onOpenSpotlightArticle() {
    const art = this.data.spotlightArticle;
    if (!art) return;
    wx.navigateTo({ url: `/subpackages/science/pages/article-detail/article-detail?id=${art.id}` });
  },
});
