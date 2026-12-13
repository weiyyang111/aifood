import { IAppOption } from "../../../../app";
import { PlanRecipeSummary, recommendByScene } from "../../../../services/api";
import { ensureLogin, getCachedUser } from "../../../../services/auth";
import { SCENE_LIST } from "../../../../services/config";
import { ApiError } from "../../../../services/request";
import { trackEvent } from "../../../../services/tracker";

Page({
  data: {
    scenes: SCENE_LIST,
    selectedScene: "dinner_30m",
    sceneTitle: "",
    mealPlanId: 0,
    estimatedMinutes: 0,
    recipes: [] as PlanRecipeSummary[],
    loading: false,
  },

  onLoad() {
    this.fetchSceneTable("dinner_30m");
  },

  onSelectScene(e: WechatMiniprogram.BaseEvent) {
    const code = String(e.currentTarget.dataset.code || "dinner_30m");
    this.setData({ selectedScene: code });
    this.fetchSceneTable(code);
  },

  async fetchSceneTable(sceneCode: string, replaceRecipeId?: number) {
    if (this.data.loading) return;
    this.setData({ loading: true });
    try {
      const user = await ensureLogin();
      const res = await recommendByScene({
        scene_code: sceneCode,
        servings: user.default_servings || 2,
        replace_recipe_id: replaceRecipeId ?? null,
        current_recipe_ids: this.data.recipes.map((r) => r.recipe_id),
      });
      this.setData({
        mealPlanId: res.meal_plan_id,
        sceneTitle: res.scene_title,
        estimatedMinutes: res.estimated_total_minutes,
        recipes: res.recipes || [],
      });
      trackEvent("scene_recommended", { scene_code: sceneCode, is_swap: Boolean(replaceRecipeId) });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "加载场景推荐失败";
      wx.showToast({ title: msg, icon: "none" });
    } finally {
      this.setData({ loading: false });
    }
  },

  onSwapDish(e: WechatMiniprogram.CustomEvent<{ recipe_id: number }>) {
    this.fetchSceneTable(this.data.selectedScene, e.detail.recipe_id);
  },

  onSwapTable() {
    this.fetchSceneTable(this.data.selectedScene);
  },

  onTapRecipe(e: WechatMiniprogram.CustomEvent<{ recipe_id: number }>) {
    wx.navigateTo({ url: `/pages/recipe-detail/recipe-detail?id=${e.detail.recipe_id}` });
  },

  onGoSchedule() {
    if (this.data.recipes.length === 0) return;
    const user = getCachedUser();
    const app = getApp<IAppOption>();
    app.globalData.pendingScheduleData = {
      mealPlanId: this.data.mealPlanId,
      planKey: "scene_table",
      recipeIds: this.data.recipes.map((r) => r.recipe_id),
      stoveCount: user?.default_stove_count ?? 2,
      hasRiceCooker: user?.has_rice_cooker ?? true,
    };
    wx.navigateTo({ url: "/pages/cooking-schedule/cooking-schedule" });
  },

  onShareAppMessage() {
    const names = this.data.recipes.map((r) => r.title).join(" + ");
    return {
      title: `今晚菜单：${names || "食有方家庭推荐"}`,
      path: "/subpackages/scene/pages/index/index",
    };
  },
});
