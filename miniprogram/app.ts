import { ensureLogin } from "./services/auth";
import { IngredientSuggestItem, RecommendByIngredientsResponse, UserProfile } from "./services/api";
import { CLOUDRUN_CONFIG } from "./services/config";
import { flushEvents, trackEvent } from "./services/tracker";

export interface IAppOption {
  globalData: {
    user: UserProfile | null;
    latestRecommendResult: RecommendByIngredientsResponse | null;
    pendingScheduleData: {
      mealPlanId: number;
      planKey: string;
      recipeIds: number[];
      stoveCount?: number;
      hasRiceCooker?: boolean;
    } | null;
    pendingHomeIngredient: IngredientSuggestItem | null;
  };
}

App<IAppOption>({
  globalData: {
    user: null,
    latestRecommendResult: null,
    pendingScheduleData: null,
    pendingHomeIngredient: null,
  },

  onLaunch() {
    if (CLOUDRUN_CONFIG.envId.trim() && typeof wx !== "undefined" && wx.cloud?.init) {
      wx.cloud.init({
        env: CLOUDRUN_CONFIG.envId.trim(),
        traceUser: true,
      });
    }
    ensureLogin()
      .then((user) => {
        this.globalData.user = user;
        trackEvent("app_launch", { tier: user.membership_tier });
      })
      .catch(() => {
        trackEvent("app_launch", { auth: "deferred" });
      });
  },

  onHide() {
    flushEvents();
  },
});
