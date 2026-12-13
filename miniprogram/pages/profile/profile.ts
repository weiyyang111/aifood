import {
  FavoriteItem,
  FeedbackItem,
  listFavorites,
  listFeedbacks,
  QuotaRemaining,
  removeFavorite,
  UserProfile,
} from "../../services/api";
import { ensureLogin, fetchMe } from "../../services/auth";
import { RATING_TAGS } from "../../services/config";

interface DisplayFeedback extends FeedbackItem {
  ratingLabel: string;
}

const RATING_LABEL_MAP: Record<string, string> = RATING_TAGS.reduce(
  (acc, item) => {
    acc[item.code] = item.label;
    return acc;
  },
  {} as Record<string, string>
);

Page({
  data: {
    user: null as UserProfile | null,
    quota: {
      ai_meal_recommend: 3,
      cooking_schedule: 3,
      rag_ask: 5,
    } as QuotaRemaining,
    favorites: [] as FavoriteItem[],
    feedbacks: [] as DisplayFeedback[],
  },

  onShow() {
    this.loadProfileData();
  },

  async loadProfileData() {
    try {
      await ensureLogin();
      const [me, favRes, fbRes] = await Promise.all([
        fetchMe(),
        listFavorites(),
        listFeedbacks(),
      ]);
      const mappedFb: DisplayFeedback[] = (fbRes.items || []).map((f) => ({
        ...f,
        ratingLabel: RATING_LABEL_MAP[f.rating_tag] || f.rating_tag,
      }));
      this.setData({
        user: me.user,
        quota: me.daily_quota_remaining,
        favorites: favRes.items || [],
        feedbacks: mappedFb,
      });
    } catch {
      // Offline fallback
    }
  },

  onOpenFavorite(e: WechatMiniprogram.BaseEvent) {
    const idx = Number(e.currentTarget.dataset.index);
    const fav = this.data.favorites[idx];
    if (!fav) return;
    if (fav.target_type === "recipe") {
      wx.navigateTo({ url: `/pages/recipe-detail/recipe-detail?id=${fav.target_id}` });
    } else if (fav.target_type === "science_article") {
      wx.navigateTo({ url: `/subpackages/science/pages/article-detail/article-detail?id=${fav.target_id}` });
    }
  },

  async onRemoveFavorite(e: WechatMiniprogram.BaseEvent) {
    const idx = Number(e.currentTarget.dataset.index);
    const fav = this.data.favorites[idx];
    if (!fav) return;
    try {
      await removeFavorite(fav.target_type, fav.target_id);
      this.setData({
        favorites: this.data.favorites.filter((_, i) => i !== idx),
      });
      wx.showToast({ title: "已移除收藏", icon: "none" });
    } catch {
      wx.showToast({ title: "操作失败", icon: "none" });
    }
  },
});
