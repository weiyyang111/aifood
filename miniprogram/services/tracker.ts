import { STORAGE_KEYS } from "./config";
import { request } from "./request";

interface QueuedEvent {
  session_id: string;
  event_name: string;
  event_props: Record<string, unknown>;
}

const queue: QueuedEvent[] = [];
let cachedSessionId = "";

function getSessionId(): string {
  if (cachedSessionId) return cachedSessionId;
  try {
    const saved = wx.getStorageSync(STORAGE_KEYS.SESSION_ID) as string | undefined;
    if (saved) {
      cachedSessionId = saved;
      return saved;
    }
    cachedSessionId = `sess_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
    wx.setStorageSync(STORAGE_KEYS.SESSION_ID, cachedSessionId);
  } catch {
    cachedSessionId = `sess_${Date.now().toString(36)}`;
  }
  return cachedSessionId;
}

export function trackEvent(eventName: string, eventProps: Record<string, unknown> = {}): void {
  queue.push({
    session_id: getSessionId(),
    event_name: eventName,
    event_props: eventProps,
  });
  if (queue.length >= 8) {
    flushEvents();
  }
}

export function flushEvents(): void {
  if (queue.length === 0) return;
  const batch = queue.splice(0, 50);
  request<{ accepted: number }>({
    url: "/analytics/events",
    method: "POST",
    data: { events: batch },
    skipAuthRetry: true,
  }).catch(() => {
    // Analytics must never interrupt user flow
  });
}
