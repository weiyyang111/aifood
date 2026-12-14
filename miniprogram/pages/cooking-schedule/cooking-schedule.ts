import { IAppOption } from "../../app";
import {
  CookingScheduleResponse,
  generateCookingSchedule,
  submitFeedback,
  TimelineStep,
} from "../../services/api";
import { setCachedQuota } from "../../services/auth";
import { RATING_TAGS, STORAGE_KEYS } from "../../services/config";
import { isApiError } from "../../services/request";
import { trackEvent } from "../../services/tracker";
import { TimerItem, TimerManager } from "../../utils/timer-manager";

interface DisplayStep extends TimelineStep {
  stationClass: string;
  timerMinutes: number;
}

const STATION_CLASS_MAP: Record<string, string> = {
  rice_cooker: "st-rice",
  prep: "st-prep",
  stove_1: "st-stove1",
  stove_2: "st-stove2",
  steamer: "st-steamer",
};

const timerManager = new TimerManager({
  storage: {
    get() {
      try {
        return String(wx.getStorageSync(STORAGE_KEYS.TIMERS) || "");
      } catch {
        return "";
      }
    },
    set(v: string) {
      try {
        wx.setStorageSync(STORAGE_KEYS.TIMERS, v);
      } catch {
        // Ignore
      }
    },
  },
});

Page({
  data: {
    mealPlanId: 0,
    planKey: "direct_make",
    recipeIds: [] as number[],
    stoveCount: 2,
    hasRiceCooker: true,
    cookRice: true,
    loading: false,
    serialMinutes: 0,
    parallelMinutes: 0,
    savedMinutes: 0,
    scheduleReady: false,
    loadError: "",
    timelineSteps: [] as DisplayStep[],
    timers: [] as TimerItem[],
    showFeedbackModal: false,
    ratingTags: RATING_TAGS,
    selectedRating: "loved",
    actualMinutesInput: "",
    feedbackNote: "",
    submittingFeedback: false,
  },

  _tickHandle: 0 as number,

  onLoad(query: Record<string, string | undefined>) {
    const app = getApp<IAppOption>();
    const pending = app.globalData.pendingScheduleData;
    if (pending) {
      this.setData({
        mealPlanId: pending.mealPlanId,
        planKey: pending.planKey,
        recipeIds: pending.recipeIds,
        stoveCount: pending.stoveCount ?? 2,
        hasRiceCooker: pending.hasRiceCooker ?? true,
      });
    } else if (query.recipeIds) {
      const ids = query.recipeIds
        .split(",")
        .map((x) => Number(x))
        .filter((x) => x > 0);
      this.setData({
        mealPlanId: Number(query.planId || 0),
        planKey: query.planKey || "direct_make",
        recipeIds: ids,
      });
    }

    this.loadSchedule();
  },

  onShow() {
    this.syncTimers();
    this.startTickLoop();
  },

  onHide() {
    this.stopTickLoop();
  },

  onUnload() {
    this.stopTickLoop();
  },

  startTickLoop() {
    this.stopTickLoop();
    const handle = setInterval(() => {
      this.syncTimers();
    }, 1000) as unknown as number;
    this._tickHandle = handle;
  },

  stopTickLoop() {
    if (this._tickHandle) {
      clearInterval(this._tickHandle);
      this._tickHandle = 0;
    }
  },

  syncTimers() {
    const snapshot = timerManager.getSnapshot();
    const finished = timerManager.consumeFinished();
    this.setData({ timers: snapshot });

    if (finished.length > 0) {
      if (typeof wx.vibrateLong === "function") {
        wx.vibrateLong({});
      }
      const names = finished.map((t) => t.label).join("、");
      wx.showModal({
        title: "⏱ 厨房计时时间到",
        content: `步骤「${names}」已完成计时，请及时查看锅内情况！`,
        showCancel: false,
      });
    }
  },

  async loadSchedule() {
    if (this.data.recipeIds.length === 0) {
      this.setData({ loadError: "未获取到菜谱信息，请返回重新选择方案" });
      return;
    }
    this.setData({ loading: true, loadError: "" });
    try {
      const res: CookingScheduleResponse = await generateCookingSchedule(this.data.mealPlanId, {
        plan_key: this.data.planKey,
        recipe_ids: this.data.recipeIds,
        appliances: {
          stove_count: this.data.stoveCount,
          has_rice_cooker: this.data.hasRiceCooker,
          cook_rice: this.data.cookRice,
        },
      });
      setCachedQuota({ cooking_schedule: res.quota_remaining });

      const steps: DisplayStep[] = (res.timeline_steps || []).map((st) => ({
        ...st,
        stationClass: STATION_CLASS_MAP[st.station] || "st-prep",
        timerMinutes: Math.max(1, st.end_min - st.start_min),
      }));

      this.setData({
        serialMinutes: res.serial_total_minutes,
        parallelMinutes: res.parallel_total_minutes,
        savedMinutes: res.saved_minutes,
        timelineSteps: steps,
        scheduleReady: true,
        loadError: "",
      });

      trackEvent("schedule_generated", {
        meal_plan_id: this.data.mealPlanId,
        stove_count: this.data.stoveCount,
        saved_minutes: res.saved_minutes,
      });
    } catch (err) {
      const msg = isApiError(err) ? err.message : "时间线生成失败，请重试";
      this.setData({ loadError: msg });
      wx.showToast({ title: msg, icon: "none" });
    } finally {
      this.setData({ loading: false });
    }
  },

  onRetrySchedule() {
    if (this.data.loading) return;
    this.loadSchedule();
  },

  onSwitchStove(e: WechatMiniprogram.BaseEvent) {
    const count = Number(e.currentTarget.dataset.count);
    if (count === this.data.stoveCount) return;
    this.setData({ stoveCount: count });
    this.loadSchedule();
  },

  onToggleRice() {
    this.setData({ cookRice: !this.data.cookRice });
    this.loadSchedule();
  },

  onStartStepTimer(e: WechatMiniprogram.BaseEvent) {
    const idx = Number(e.currentTarget.dataset.index);
    const step = this.data.timelineSteps[idx];
    if (!step) return;

    const sec = step.duration_sec > 0 ? step.duration_sec : Math.max(1, step.end_min - step.start_min) * 60;
    const label = `${step.recipe_title}·${step.station_label}`;
    timerManager.startTimer(`step_${step.step_id}_${step.recipe_id}`, label, sec, step.recipe_title);
    this.syncTimers();
    wx.showToast({ title: `已开始 ${Math.round(sec / 60)} 分钟倒计时`, icon: "none" });
  },

  onPauseTimer(e: WechatMiniprogram.CustomEvent<{ id: string }>) {
    timerManager.pauseTimer(e.detail.id);
    this.syncTimers();
  },

  onResumeTimer(e: WechatMiniprogram.CustomEvent<{ id: string }>) {
    timerManager.resumeTimer(e.detail.id);
    this.syncTimers();
  },

  onRemoveTimer(e: WechatMiniprogram.CustomEvent<{ id: string }>) {
    timerManager.removeTimer(e.detail.id);
    this.syncTimers();
  },

  onOpenRecipe(e: WechatMiniprogram.BaseEvent) {
    const rid = Number(e.currentTarget.dataset.recipeId);
    if (!rid) return;
    wx.navigateTo({ url: `/pages/recipe-detail/recipe-detail?id=${rid}` });
  },

  onOpenFeedback() {
    this.setData({
      showFeedbackModal: true,
      actualMinutesInput: String(this.data.parallelMinutes || ""),
    });
  },

  onCloseFeedback() {
    this.setData({ showFeedbackModal: false });
  },

  onSelectRating(e: WechatMiniprogram.BaseEvent) {
    this.setData({ selectedRating: String(e.currentTarget.dataset.code) });
  },

  onActualMinutesInput(e: WechatMiniprogram.Input) {
    this.setData({ actualMinutesInput: e.detail.value });
  },

  onNoteInput(e: WechatMiniprogram.Input) {
    this.setData({ feedbackNote: e.detail.value });
  },

  async onSubmitFeedback() {
    if (this.data.submittingFeedback) return;
    this.setData({ submittingFeedback: true });
    try {
      const actualMin = Number(this.data.actualMinutesInput);
      await submitFeedback({
        meal_plan_id: this.data.mealPlanId > 0 ? this.data.mealPlanId : null,
        recipe_id: this.data.recipeIds[0] || null,
        rating_tag: this.data.selectedRating,
        actual_minutes: actualMin > 0 ? actualMin : null,
        note: this.data.feedbackNote.trim() || null,
      });
      trackEvent("cooking_feedback_submitted", { rating_tag: this.data.selectedRating });
      this.setData({ showFeedbackModal: false, feedbackNote: "" });
      wx.showToast({ title: "已记录本次做饭体验！", icon: "success" });
    } catch (err) {
      const msg = isApiError(err) ? err.message : "提交失败";
      wx.showToast({ title: msg, icon: "none" });
    } finally {
      this.setData({ submittingFeedback: false });
    }
  },
});
