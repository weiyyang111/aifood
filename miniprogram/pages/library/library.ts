import {
  IngredientSuggestItem,
  listScienceArticles,
  ScienceArticleSummary,
  suggestIngredients,
} from "../../services/api";
import {
  INGREDIENT_CATEGORIES,
  LIBRARY_TYPE_LABELS,
  SCIENCE_LIBRARY_TYPES,
} from "../../services/config";

interface DisplayArticle extends ScienceArticleSummary {
  typeLabel: string;
}

const TOOL_CARDS = [
  { key: "sauce", icon: "🥣", title: "万能料汁计算器", desc: "糖醋/鱼香/凉拌按克与瓷勺精准缩放" },
  { key: "marinade", icon: "🥩", title: "腌肉嫩滑计算器", desc: "猪里脊/鸡胸/牛肉盐水打水与淀粉锁汁" },
  { key: "sub", icon: "🔄", title: "缺料替代查询", desc: "差一味料酒/淀粉/豆制品怎么平替" },
  { key: "egg", icon: "🥚", title: "蒸蛋水蛋比例", desc: "嫩滑 1:1.5 / 紧实 1:1.2 温水与时长" },
  { key: "scale", icon: "⚖️", title: "菜谱分量换算", desc: "主料线性放大，调味按 0.85 次方防过咸" },
];

Page({
  data: {
    activeTab: "ingredients" as "ingredients" | "science" | "tools",
    ingQuery: "",
    ingCategory: "",
    ingCategories: INGREDIENT_CATEGORIES,
    ingredients: [] as IngredientSuggestItem[],
    sciType: "",
    sciTypes: SCIENCE_LIBRARY_TYPES,
    articles: [] as DisplayArticle[],
    toolCards: TOOL_CARDS,
  },

  onLoad() {
    this.loadIngredients();
    this.loadArticles();
  },

  onSwitchTab(e: WechatMiniprogram.BaseEvent) {
    const tab = String(e.currentTarget.dataset.tab) as "ingredients" | "science" | "tools";
    this.setData({ activeTab: tab });
  },

  onIngSearchInput(e: WechatMiniprogram.Input) {
    this.setData({ ingQuery: e.detail.value || "" });
    this.loadIngredients();
  },

  onSelectIngCat(e: WechatMiniprogram.BaseEvent) {
    this.setData({ ingCategory: String(e.currentTarget.dataset.code || "") });
    this.loadIngredients();
  },

  async loadIngredients() {
    try {
      const res = await suggestIngredients(this.data.ingQuery.trim(), this.data.ingCategory, 50);
      this.setData({ ingredients: res.items });
    } catch {
      // Ignore offline error
    }
  },

  onSelectSciType(e: WechatMiniprogram.BaseEvent) {
    this.setData({ sciType: String(e.currentTarget.dataset.code || "") });
    this.loadArticles();
  },

  async loadArticles() {
    try {
      const res = await listScienceArticles(this.data.sciType, 1, 50);
      const mapped: DisplayArticle[] = (res.items || []).map((a) => ({
        ...a,
        typeLabel: LIBRARY_TYPE_LABELS[a.library_type] || "厨房科学",
      }));
      this.setData({ articles: mapped });
    } catch {
      // Ignore
    }
  },

  onOpenIngredient(e: WechatMiniprogram.BaseEvent) {
    const id = Number(e.currentTarget.dataset.id);
    wx.navigateTo({ url: `/subpackages/science/pages/ingredient-detail/ingredient-detail?id=${id}` });
  },

  onOpenArticle(e: WechatMiniprogram.BaseEvent) {
    const id = Number(e.currentTarget.dataset.id);
    wx.navigateTo({ url: `/subpackages/science/pages/article-detail/article-detail?id=${id}` });
  },

  onOpenTool(e: WechatMiniprogram.BaseEvent) {
    const key = String(e.currentTarget.dataset.key || "sauce");
    wx.navigateTo({ url: `/subpackages/tools/pages/index/index?tab=${key}` });
  },
});
