import { formatSeconds, TimerItem } from "../../utils/timer-manager";

interface DisplayTimer extends TimerItem {
  formattedRemaining: string;
}

Component({
  properties: {
    timers: {
      type: Array,
      value: [] as TimerItem[],
      observer(val: TimerItem[]) {
        const mapped: DisplayTimer[] = (val || []).map((t) => ({
          ...t,
          formattedRemaining: formatSeconds(t.remainingSec),
        }));
        this.setData({ displayTimers: mapped });
      },
    },
  },

  data: {
    displayTimers: [] as DisplayTimer[],
  },

  methods: {
    onTogglePause(e: WechatMiniprogram.BaseEvent) {
      const id = String(e.currentTarget.dataset.id);
      const status = String(e.currentTarget.dataset.status);
      if (status === "running") {
        this.triggerEvent("pause", { id });
      } else if (status === "paused") {
        this.triggerEvent("resume", { id });
      }
    },

    onRemove(e: WechatMiniprogram.BaseEvent) {
      const id = String(e.currentTarget.dataset.id);
      this.triggerEvent("remove", { id });
    },
  },
});
