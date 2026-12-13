import {
  addFavorite,
  askScienceArticle,
  CitationItem,
  getScienceArticleDetail,
  ScienceArticleDetail,
} from "../../../../services/api";
import { ensureLogin } from "../../../../services/auth";
import { ERR_CODES, LIBRARY_TYPE_LABELS } from "../../../../services/config";
import { ApiError } from "../../../../services/request";
import { trackEvent } from "../../../../services/tracker";

Page({
  data: {
    articleId: 0,
    article: null as ScienceArticleDetail | null,
    typeLabel: "",
    question: "",
    asking: false,
    answerMarkdown: "",
    answerSource: "",
    citations: [] as CitationItem[],
  },

  onLoad(query: Record<string, string | undefined>) {
    const id = Number(query.id || 0);
    if (!id) return;
    this.setData({ articleId: id });
    this.loadArticle(id);
  },

  async loadArticle(id: number) {
    try {
      const detail = await getScienceArticleDetail(id);
      this.setData({
        article: detail,
        typeLabel: LIBRARY_TYPE_LABELS[detail.library_type] || "厨房科学",
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "文章加载失败";
      wx.showToast({ title: msg, icon: "none" });
    }
  },

  onQuestionInput(e: WechatMiniprogram.Input) {
    this.setData({ question: e.detail.value });
  },

  async onAskQuestion() {
    const q = this.data.question.trim();
    if (q.length < 2) {
      wx.showToast({ title: "请输入至少 2 个字的问题", icon: "none" });
      return;
    }
    if (this.data.asking) return;
    this.setData({ asking: true });
    try {
      await ensureLogin();
      const res = await askScienceArticle(this.data.articleId, q);
      this.setData({
        answerMarkdown: res.answer_markdown,
        answerSource: res.source,
        citations: res.citations || [],
      });
      trackEvent("science_ask", { article_id: this.data.articleId, source: res.source });
    } catch (err) {
      if (err instanceof ApiError && err.code === ERR_CODES.CONTENT_SAFETY) {
        wx.showToast({ title: err.message, icon: "none", duration: 2500 });
      } else if (err instanceof ApiError && err.code === ERR_CODES.QUOTA_EXCEEDED) {
        wx.showToast({ title: "今日追问次数已用完", icon: "none" });
      } else {
        const msg = err instanceof ApiError ? err.message : "追问失败";
        wx.showToast({ title: msg, icon: "none" });
      }
    } finally {
      this.setData({ asking: false });
    }
  },

  async onFavoriteArticle() {
    if (!this.data.articleId) return;
    try {
      await ensureLogin();
      await addFavorite("science_article", this.data.articleId);
      wx.showToast({ title: "已收藏科普卡片", icon: "success" });
    } catch {
      wx.showToast({ title: "收藏失败", icon: "none" });
    }
  },

  onOpenIngredient(e: WechatMiniprogram.BaseEvent) {
    const id = Number(e.currentTarget.dataset.id);
    wx.navigateTo({ url: `/subpackages/science/pages/ingredient-detail/ingredient-detail?id=${id}` });
  },

  onOpenRecipe(e: WechatMiniprogram.BaseEvent) {
    const id = Number(e.currentTarget.dataset.id);
    wx.navigateTo({ url: `/pages/recipe-detail/recipe-detail?id=${id}` });
  },
});
