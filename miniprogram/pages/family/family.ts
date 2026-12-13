import { ensureLogin, updatePreferences } from "../../services/auth";
import { ALLERGEN_OPTIONS } from "../../services/config";

interface AllergenChoice {
  code: string;
  label: string;
  selected: boolean;
}

Page({
  data: {
    defaultServings: 2,
    defaultStoveCount: 2,
    hasRiceCooker: true,
    servingOptions: [1, 2, 3, 4, 5, 6],
    allergenChoices: [] as AllergenChoice[],
    saving: false,
  },

  onShow() {
    this.loadPreferences();
  },

  async loadPreferences() {
    try {
      const user = await ensureLogin();
      const activeSet = new Set(user.allergen_tags || []);
      const choices: AllergenChoice[] = ALLERGEN_OPTIONS.map((opt) => ({
        code: opt.code,
        label: opt.label,
        selected: activeSet.has(opt.code),
      }));
      this.setData({
        defaultServings: user.default_servings || 2,
        defaultStoveCount: user.default_stove_count ?? 2,
        hasRiceCooker: user.has_rice_cooker ?? true,
        allergenChoices: choices,
      });
    } catch {
      const choices: AllergenChoice[] = ALLERGEN_OPTIONS.map((opt) => ({
        code: opt.code,
        label: opt.label,
        selected: false,
      }));
      this.setData({ allergenChoices: choices });
    }
  },

  onSelectServings(e: WechatMiniprogram.BaseEvent) {
    this.setData({ defaultServings: Number(e.currentTarget.dataset.val) });
  },

  onSelectStove(e: WechatMiniprogram.BaseEvent) {
    this.setData({ defaultStoveCount: Number(e.currentTarget.dataset.val) });
  },

  onToggleRiceCooker() {
    this.setData({ hasRiceCooker: !this.data.hasRiceCooker });
  },

  onToggleAllergen(e: WechatMiniprogram.BaseEvent) {
    const code = String(e.currentTarget.dataset.code);
    const updated = this.data.allergenChoices.map((item) =>
      item.code === code ? { ...item, selected: !item.selected } : item
    );
    this.setData({ allergenChoices: updated });
  },

  async onSavePreferences() {
    if (this.data.saving) return;
    this.setData({ saving: true });
    try {
      const allergenTags = this.data.allergenChoices
        .filter((item) => item.selected)
        .map((item) => item.code);

      await updatePreferences({
        default_servings: this.data.defaultServings,
        default_stove_count: this.data.defaultStoveCount,
        has_rice_cooker: this.data.hasRiceCooker,
        allergen_tags: allergenTags,
      });
      wx.showToast({ title: "偏好设置已保存", icon: "success" });
    } catch {
      wx.showToast({ title: "保存失败，请检查网络", icon: "none" });
    } finally {
      this.setData({ saving: false });
    }
  },
});
