import { IAppOption } from "../../app";
import { addFavorite, MealPlanCard } from "../../services/api";
import { getCachedUser } from "../../services/auth";
import { trackEvent } from "../../services/tracker";

const PLAN_BADGE_MAP: Record<string, string> = {
  direct_make: "现有直接做",
  add_few: "少补料升级",
  creative: "换口味新搭",
};

interface DisplayPlan extends MealPlanCard {
  badgeLabel: string;
}

Page({
  data: {
    mealPlanId: 0,
    degraded: false,
    cacheHit: false,
    plans: [] as DisplayPlan[],
  },

  onLoad() {
    const app = getApp<IAppOption>();
    const res = app.globalData.latestRecommendResult;
    if (!res) {
      return;
    }
    const displayPlans: DisplayPlan[] = (res.plans || []).map((p) => ({
      ...p,
      badgeLabel: PLAN_BADGE_MAP[p.plan_key] || "推荐方案",
    }));
    this.setData({
      mealPlanId: res.meal_plan_id,
      degraded: res.degraded,
      cacheHit: res.cache_hit,
      plans: displayPlans,
    });
  },

  onTapRecipe(e: WechatMiniprogram.CustomEvent<{ recipe_id: number }>) {
    const rid = e.detail.recipe_id;
    wx.navigateTo({ url: `/pages/recipe-detail/recipe-detail?id=${rid}` });
  },

  onTapSchedule(e: WechatMiniprogram.BaseEvent) {
    const idx = Number(e.currentTarget.dataset.index);
    const plan = this.data.plans[idx];
    if (!plan || !plan.recipes || plan.recipes.length === 0) return;

    const user = getCachedUser();
    const app = getApp<IAppOption>();
    app.globalData.pendingScheduleData = {
      mealPlanId: this.data.mealPlanId,
      planKey: plan.plan_key,
      recipeIds: plan.recipes.map((r) => r.recipe_id),
      stoveCount: user?.default_stove_count ?? 2,
      hasRiceCooker: user?.has_rice_cooker ?? true,
    };

    trackEvent("schedule_requested", {
      meal_plan_id: this.data.mealPlanId,
      plan_key: plan.plan_key,
    });
    wx.navigateTo({ url: "/pages/cooking-schedule/cooking-schedule" });
  },

  async onFavoritePlan() {
    if (!this.data.mealPlanId) return;
    try {
      await addFavorite("meal_plan", this.data.mealPlanId);
      trackEvent("plan_favorited", { meal_plan_id: this.data.mealPlanId });
      wx.showToast({ title: "已收藏该搭配方案", icon: "success" });
    } catch {
      wx.showToast({ title: "收藏失败，请重试", icon: "none" });
    }
  },
});
