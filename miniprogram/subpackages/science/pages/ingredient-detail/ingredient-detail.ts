import { IAppOption } from "../../../../app";
import { getIngredientDetail, IngredientDetail } from "../../../../services/api";
import { CATEGORY_LABELS } from "../../../../services/config";
import { ApiError } from "../../../../services/request";

Page({
  data: {
    ingredientId: 0,
    detail: null as IngredientDetail | null,
    categoryLabel: "",
    scrollTarget: "",
  },

  onLoad(query: Record<string, string | undefined>) {
    const id = Number(query.id || 0);
    if (!id) return;
    this.setData({ ingredientId: id });
    this.loadDetail(id);
  },

  async loadDetail(id: number) {
    try {
      const detail = await getIngredientDetail(id);
      this.setData({
        detail,
        categoryLabel: CATEGORY_LABELS[detail.category] || detail.category,
      });
      wx.setNavigationBarTitle({ title: `${detail.name} · 食材档案` });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "加载食材档案失败";
      wx.showToast({ title: msg, icon: "none" });
    }
  },

  onUseToCook() {
    const d = this.data.detail;
    if (!d) return;
    const app = getApp<IAppOption>();
    app.globalData.pendingHomeIngredient = {
      id: d.id,
      name: d.name,
      aliases: d.aliases,
      pinyin_abbr: null,
      category: d.category,
      is_common_pantry: false,
      is_quick_pill: false,
      allergen_tag: d.allergen_tag,
    };
    wx.switchTab({ url: "/pages/index/index" });
  },

  onScrollToPairings() {
    this.setData({ scrollTarget: "pairings-section" });
  },

  onOpenRecipe(e: WechatMiniprogram.BaseEvent) {
    const rid = Number(e.currentTarget.dataset.id);
    if (!rid) return;
    wx.navigateTo({ url: `/pages/recipe-detail/recipe-detail?id=${rid}` });
  },

  onOpenPartner(e: WechatMiniprogram.BaseEvent) {
    const id = Number(e.currentTarget.dataset.id);
    if (!id) return;
    wx.navigateTo({ url: `/subpackages/science/pages/ingredient-detail/ingredient-detail?id=${id}` });
  },
});
