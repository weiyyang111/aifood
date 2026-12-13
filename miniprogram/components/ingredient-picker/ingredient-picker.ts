import { IngredientSuggestItem, suggestIngredients } from "../../services/api";

Component({
  properties: {
    selected: {
      type: Array,
      value: [] as IngredientSuggestItem[],
      observer(newVal: IngredientSuggestItem[]) {
        const map: Record<number, boolean> = {};
        (newVal || []).forEach((item) => {
          map[item.id] = true;
        });
        this.setData({ selectedIdMap: map });
      },
    },
    quickPills: {
      type: Array,
      value: [] as IngredientSuggestItem[],
    },
    maxCount: {
      type: Number,
      value: 12,
    },
  },

  data: {
    query: "",
    suggestions: [] as IngredientSuggestItem[],
    searching: false,
    selectedIdMap: {} as Record<number, boolean>,
    _debounceTimer: 0 as number,
  },

  methods: {
    onQueryInput(e: WechatMiniprogram.Input) {
      const q = (e.detail.value || "").trim();
      this.setData({ query: e.detail.value || "" });
      if (this.data._debounceTimer) {
        clearTimeout(this.data._debounceTimer);
      }
      if (!q) {
        this.setData({ suggestions: [], searching: false });
        return;
      }
      const timer = setTimeout(() => {
        this.runSearch(q);
      }, 220) as unknown as number;
      this.setData({ _debounceTimer: timer, searching: true });
    },

    async runSearch(q: string) {
      try {
        const res = await suggestIngredients(q, "", 12);
        this.setData({ suggestions: res.items, searching: false });
      } catch {
        this.setData({ searching: false });
      }
    },

    clearQuery() {
      this.setData({ query: "", suggestions: [], searching: false });
    },

    emitSelected(next: IngredientSuggestItem[]) {
      this.triggerEvent("change", { selected: next });
    },

    toggleIngredient(item: IngredientSuggestItem) {
      const current = (this.properties.selected || []) as IngredientSuggestItem[];
      const exists = current.some((x) => x.id === item.id);
      if (exists) {
        this.emitSelected(current.filter((x) => x.id !== item.id));
        return;
      }
      if (current.length >= this.properties.maxCount) {
        wx.showToast({ title: `最多选择 ${this.properties.maxCount} 种食材`, icon: "none" });
        return;
      }
      this.emitSelected([...current, item]);
    },

    onTapSuggestion(e: WechatMiniprogram.BaseEvent) {
      const idx = Number(e.currentTarget.dataset.index);
      const item = this.data.suggestions[idx];
      if (!item) return;
      this.toggleIngredient(item);
      this.setData({ query: "", suggestions: [] });
    },

    onTapQuickPill(e: WechatMiniprogram.BaseEvent) {
      const idx = Number(e.currentTarget.dataset.index);
      const list = (this.properties.quickPills || []) as IngredientSuggestItem[];
      const item = list[idx];
      if (!item) return;
      this.toggleIngredient(item);
    },

    onRemoveSelected(e: WechatMiniprogram.BaseEvent) {
      const id = Number(e.currentTarget.dataset.id);
      const current = (this.properties.selected || []) as IngredientSuggestItem[];
      this.emitSelected(current.filter((x) => x.id !== id));
    },

    onClearAll() {
      this.emitSelected([]);
    },

    onFillCommon() {
      const pills = (this.properties.quickPills || []) as IngredientSuggestItem[];
      const preferred = pills.slice(0, 4);
      if (preferred.length > 0) {
        this.emitSelected(preferred);
      }
    },

    onTapPhase2Feature() {
      wx.showToast({
        title: "拍照/语音识菜正在内测，二期优先向首批体验官开放",
        icon: "none",
        duration: 2400,
      });
    },
  },
});
