import { IAppOption } from "../../app";
import {
  addFavorite,
  askRecipe,
  getRecipeDetail,
  RecipeAskResponse,
  RecipeDetail,
  RecipeIngredientItem,
  removeFavorite,
} from "../../services/api";
import { ensureLogin } from "../../services/auth";
import { DISH_ROLE_LABELS, ERR_CODES } from "../../services/config";
import { ApiError } from "../../services/request";
import { trackEvent } from "../../services/tracker";
import { scaleRecipeIngredients } from "../../utils/calculator";

Page({
  data: {
    recipeId: 0,
    recipe: null as RecipeDetail | null,
    roleLabel: "",
    targetServings: 2,
    servingOptions: [1, 2, 3, 4],
    mainIngredients: [] as RecipeIngredientItem[],
    subIngredients: [] as RecipeIngredientItem[],
    seasoningIngredients: [] as RecipeIngredientItem[],
    favorited: false,
    asking: false,
    askResult: null as RecipeAskResponse | null,
    showMissingPicker: false,
  },

  _baseIngredients: [] as RecipeIngredientItem[],

  onLoad(query: Record<string, string | undefined>) {
    const id = Number(query.id || 0);
    if (!id) {
      wx.showToast({ title: "缺少菜谱 ID", icon: "none" });
      return;
    }
    this.setData({ recipeId: id });
    this.fetchDetail(id);
  },

  async fetchDetail(recipeId: number) {
    try {
      const detail = await getRecipeDetail(recipeId);
      this._baseIngredients = detail.ingredients || [];
      this.setData({
        recipe: detail,
        roleLabel: DISH_ROLE_LABELS[detail.dish_role] || "家常菜",
        targetServings: detail.base_servings,
      });
      this.recomputeGroups(detail.base_servings, detail.base_servings);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "加载菜谱失败";
      wx.showToast({ title: msg, icon: "none" });
    }
  },

  recomputeGroups(baseServings: number, targetServings: number) {
    const scaled = scaleRecipeIngredients(this._baseIngredients, baseServings, targetServings);
    this.setData({
      mainIngredients: scaled.filter((i) => i.role === "main"),
      subIngredients: scaled.filter((i) => i.role === "sub"),
      seasoningIngredients: scaled.filter((i) => i.role === "seasoning"),
    });
  },

  onSelectServings(e: WechatMiniprogram.BaseEvent) {
    const servings = Number(e.currentTarget.dataset.val);
    const base = this.data.recipe?.base_servings || 2;
    this.setData({ targetServings: servings });
    this.recomputeGroups(base, servings);
  },

  async runAsk(payload: {
    action: "why_pairing" | "missing_ingredient" | "how_better";
    missing_ingredient_id?: number;
  }) {
    if (this.data.asking) return;
    this.setData({ asking: true, showMissingPicker: false });
    try {
      await ensureLogin();
      const res = await askRecipe(this.data.recipeId, payload);
      this.setData({ askResult: res });
      trackEvent("recipe_ask", {
        recipe_id: this.data.recipeId,
        action: payload.action,
        source: res.source,
      });
    } catch (err) {
      if (err instanceof ApiError && err.code === ERR_CODES.QUOTA_EXCEEDED) {
        wx.showToast({ title: "今日科学追问次数已用完", icon: "none" });
      } else {
        const msg = err instanceof ApiError ? err.message : "问答加载失败";
        wx.showToast({ title: msg, icon: "none" });
      }
    } finally {
      this.setData({ asking: false });
    }
  },

  onAskWhyPairing() {
    this.runAsk({ action: "why_pairing" });
  },

  onOpenMissingPicker() {
    this.setData({ showMissingPicker: true });
  },

  onCloseMissingPicker() {
    this.setData({ showMissingPicker: false });
  },

  onPickMissingIngredient(e: WechatMiniprogram.BaseEvent) {
    const ingId = Number(e.currentTarget.dataset.id);
    this.runAsk({ action: "missing_ingredient", missing_ingredient_id: ingId });
  },

  onAskHowBetter() {
    this.runAsk({ action: "how_better" });
  },

  onCloseAskResult() {
    this.setData({ askResult: null });
  },

  async onToggleFavorite() {
    if (!this.data.recipeId) return;
    try {
      await ensureLogin();
      if (this.data.favorited) {
        await removeFavorite("recipe", this.data.recipeId);
        this.setData({ favorited: false });
        wx.showToast({ title: "已取消收藏", icon: "none" });
      } else {
        await addFavorite("recipe", this.data.recipeId);
        this.setData({ favorited: true });
        trackEvent("recipe_favorited", { recipe_id: this.data.recipeId });
        wx.showToast({ title: "已收藏菜谱", icon: "success" });
      }
    } catch {
      wx.showToast({ title: "操作失败", icon: "none" });
    }
  },

  onGoSchedule() {
    if (!this.data.recipeId) return;
    const app = getApp<IAppOption>();
    app.globalData.pendingScheduleData = {
      mealPlanId: 0,
      planKey: "single_recipe",
      recipeIds: [this.data.recipeId],
      stoveCount: 2,
      hasRiceCooker: true,
    };
    wx.navigateTo({ url: "/pages/cooking-schedule/cooking-schedule" });
  },
});
