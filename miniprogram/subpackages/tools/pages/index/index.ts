import {
  listFormulas,
  searchSubstitutions,
  SeasoningFormula,
  SubstitutionItem,
} from "../../../../services/api";
import {
  calculateMarinade,
  calculateSauce,
  calculateSteamedEgg,
  MarinadeResult,
  ScalableIngredient,
  ScaledFormulaItem,
  scaleRecipeIngredients,
  SteamedEggResult,
} from "../../../../utils/calculator";

const FALLBACK_SAUCE: SeasoningFormula = {
  id: 0,
  formula_code: "sweet_sour_sauce",
  title: "经典12345糖醋汁",
  category: "sauce",
  base_weight_g: 400,
  items_json: [
    { name: "料酒", ratio_per_base: 15, unit: "ml", spoon_hint: "约1瓷勺" },
    { name: "生抽", ratio_per_base: 30, unit: "ml", spoon_hint: "约2瓷勺" },
    { name: "白糖", ratio_per_base: 45, unit: "g", spoon_hint: "约3瓷勺" },
    { name: "陈醋", ratio_per_base: 60, unit: "ml", spoon_hint: "约4瓷勺" },
    { name: "清水", ratio_per_base: 75, unit: "ml", spoon_hint: "约5瓷勺" },
  ],
  usage_tips: "适合糖醋排骨、糖醋里脊、糖醋荷包蛋。",
};

const SAMPLE_BASE_RECIPE_ITEMS: ScalableIngredient[] = [
  { ingredient_id: 1, name: "猪里脊（主料·线性放大）", role: "main", amount_value: 200, amount_unit: "克", amount_text: "200克", is_optional: false },
  { ingredient_id: 2, name: "青椒（辅料·线性放大）", role: "sub", amount_value: 150, amount_unit: "克", amount_text: "150克", is_optional: false },
  { ingredient_id: 3, name: "鸡蛋（按0.5个取整）", role: "main", amount_value: 2, amount_unit: "个", amount_text: "2个", is_optional: false },
  { ingredient_id: 4, name: "食盐（调味·0.85次方防过咸）", role: "seasoning", amount_value: 4, amount_unit: "克", amount_text: "4克", is_optional: false },
  { ingredient_id: 5, name: "生抽（调味·0.85次方防过咸）", role: "seasoning", amount_value: 15, amount_unit: "ml", amount_text: "15ml", is_optional: false },
];

const TOOL_TABS = [
  { key: "sauce", label: "万能料汁" },
  { key: "marinade", label: "腌肉计算" },
  { key: "sub", label: "食材替代" },
  { key: "egg", label: "蒸蛋比例" },
  { key: "scale", label: "分量换算" },
];

Page({
  data: {
    tabs: TOOL_TABS,
    activeTab: "sauce",

    // 1. Sauce
    sauceFormulas: [FALLBACK_SAUCE] as SeasoningFormula[],
    sauceIndex: 0,
    sauceWeightG: 400,
    sauceResult: [] as ScaledFormulaItem[],

    // 2. Marinade
    meatType: "pork" as "pork" | "chicken" | "beef",
    meatWeightG: 250,
    cookMethod: "stir_fry" as "stir_fry" | "pan_sear",
    marinadeResult: null as MarinadeResult | null,

    // 3. Substitutions
    subQuery: "料酒",
    subItems: [] as SubstitutionItem[],

    // 4. Steamed Egg
    eggMode: "count" as "count" | "grams",
    eggValue: 3,
    eggTexture: "silky" as "silky" | "firm",
    eggResult: null as SteamedEggResult | null,

    // 5. Serving scaler
    baseServings: 2,
    targetServings: 4,
    scaledItems: [] as ScalableIngredient[],
  },

  onLoad(query: Record<string, string | undefined>) {
    const tab = query.tab && TOOL_TABS.some((t) => t.key === query.tab) ? query.tab : "sauce";
    this.setData({ activeTab: tab });
    this.loadFormulas();
    this.recomputeSauce();
    this.recomputeMarinade();
    this.runSubSearch("料酒");
    this.recomputeEgg();
    this.recomputeScale();
  },

  onSwitchTab(e: WechatMiniprogram.BaseEvent) {
    this.setData({ activeTab: String(e.currentTarget.dataset.key || "sauce") });
  },

  async loadFormulas() {
    try {
      const res = await listFormulas("sauce");
      if (res.items && res.items.length > 0) {
        this.setData({ sauceFormulas: res.items, sauceIndex: 0 });
        this.recomputeSauce();
      }
    } catch {
      // Keep fallback formula
    }
  },

  onSelectSauce(e: WechatMiniprogram.BaseEvent) {
    const idx = Number(e.currentTarget.dataset.index);
    const fm = this.data.sauceFormulas[idx];
    this.setData({ sauceIndex: idx, sauceWeightG: fm?.base_weight_g || 400 });
    this.recomputeSauce();
  },

  onSauceWeightInput(e: WechatMiniprogram.Input) {
    const val = Math.max(50, Number(e.detail.value || 250));
    this.setData({ sauceWeightG: val });
    this.recomputeSauce();
  },

  recomputeSauce() {
    const fm = this.data.sauceFormulas[this.data.sauceIndex] || FALLBACK_SAUCE;
    this.setData({
      sauceResult: calculateSauce(fm, this.data.sauceWeightG),
    });
  },

  onSelectMeatType(e: WechatMiniprogram.BaseEvent) {
    this.setData({ meatType: String(e.currentTarget.dataset.val) as "pork" | "chicken" | "beef" });
    this.recomputeMarinade();
  },

  onSelectMeatMethod(e: WechatMiniprogram.BaseEvent) {
    this.setData({ cookMethod: String(e.currentTarget.dataset.val) as "stir_fry" | "pan_sear" });
    this.recomputeMarinade();
  },

  onMeatWeightInput(e: WechatMiniprogram.Input) {
    const val = Math.max(50, Number(e.detail.value || 250));
    this.setData({ meatWeightG: val });
    this.recomputeMarinade();
  },

  recomputeMarinade() {
    this.setData({
      marinadeResult: calculateMarinade(this.data.meatType, this.data.meatWeightG, this.data.cookMethod),
    });
  },

  onSubQueryInput(e: WechatMiniprogram.Input) {
    this.setData({ subQuery: e.detail.value || "" });
  },

  onSearchSub() {
    this.runSubSearch(this.data.subQuery.trim());
  },

  async runSubSearch(q: string) {
    try {
      const res = await searchSubstitutions(q);
      this.setData({ subItems: res.items || [] });
    } catch {
      this.setData({ subItems: [] });
    }
  },

  onSelectEggMode(e: WechatMiniprogram.BaseEvent) {
    const mode = String(e.currentTarget.dataset.val) as "count" | "grams";
    this.setData({ eggMode: mode, eggValue: mode === "count" ? 3 : 150 });
    this.recomputeEgg();
  },

  onSelectEggTexture(e: WechatMiniprogram.BaseEvent) {
    this.setData({ eggTexture: String(e.currentTarget.dataset.val) as "silky" | "firm" });
    this.recomputeEgg();
  },

  onEggValueInput(e: WechatMiniprogram.Input) {
    const val = Number(e.detail.value || (this.data.eggMode === "count" ? 2 : 100));
    this.setData({ eggValue: val });
    this.recomputeEgg();
  },

  recomputeEgg() {
    this.setData({
      eggResult: calculateSteamedEgg(this.data.eggValue, this.data.eggMode, this.data.eggTexture),
    });
  },

  onSelectBaseServings(e: WechatMiniprogram.BaseEvent) {
    this.setData({ baseServings: Number(e.currentTarget.dataset.val) });
    this.recomputeScale();
  },

  onSelectTargetServings(e: WechatMiniprogram.BaseEvent) {
    this.setData({ targetServings: Number(e.currentTarget.dataset.val) });
    this.recomputeScale();
  },

  recomputeScale() {
    this.setData({
      scaledItems: scaleRecipeIngredients(
        SAMPLE_BASE_RECIPE_ITEMS,
        this.data.baseServings,
        this.data.targetServings
      ),
    });
  },
});
