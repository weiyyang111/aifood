import { PlanRecipeSummary } from "../../services/api";
import { DISH_ROLE_LABELS } from "../../services/config";

Component({
  properties: {
    recipe: {
      type: Object,
      value: {} as WechatMiniprogram.IAnyObject,
      observer(val: WechatMiniprogram.IAnyObject) {
        const rec = val as unknown as PlanRecipeSummary;
        const role = rec?.dish_role || "meat_main";
        this.setData({
          roleLabel: DISH_ROLE_LABELS[role] || "家常菜",
          displayTime: rec?.total_time_min || rec?.cook_time_min || 15,
        });
      },
    },
    showSwap: {
      type: Boolean,
      value: false,
    },
  },

  data: {
    roleLabel: "家常菜",
    displayTime: 15,
  },

  methods: {
    onTapCard() {
      const recipe = this.data.recipe as unknown as PlanRecipeSummary;
      if (!recipe || !recipe.recipe_id) return;
      this.triggerEvent("tapcard", { recipe_id: recipe.recipe_id });
    },

    onTapSwap() {
      const recipe = this.data.recipe as unknown as PlanRecipeSummary;
      if (!recipe || !recipe.recipe_id) return;
      this.triggerEvent("swap", { recipe_id: recipe.recipe_id });
    },
  },
});
