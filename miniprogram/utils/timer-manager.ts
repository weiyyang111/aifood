/**
 * Anti-drift multi-task countdown timer manager based on absolute wall-clock timestamps.
 * Survives WeChat MiniProgram background suspension without `setInterval` drift.
 */

export type TimerStatus = "running" | "paused" | "finished";

export interface TimerItem {
  id: string;
  label: string;
  recipeTitle: string;
  durationSec: number;
  targetTimestamp: number;
  remainingSec: number;
  status: TimerStatus;
  notified: boolean;
}

export interface TimerStorageAdapter {
  get(): string;
  set(value: string): void;
}

export function formatSeconds(totalSeconds: number): string {
  const sec = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(sec / 60);
  const rem = sec % 60;
  const mm = mins < 10 ? `0${mins}` : String(mins);
  const ss = rem < 10 ? `0${rem}` : String(rem);
  return `${mm}:${ss}`;
}

export class TimerManager {
  private items: TimerItem[] = [];
  private readonly nowFn: () => number;
  private readonly storage?: TimerStorageAdapter;

  constructor(options?: { nowFn?: () => number; storage?: TimerStorageAdapter }) {
    this.nowFn = options?.nowFn ?? (() => Date.now());
    this.storage = options?.storage;
    this.restore();
  }

  private persist(): void {
    if (!this.storage) return;
    try {
      this.storage.set(JSON.stringify(this.items));
    } catch {
      // Ignore storage write failure
    }
  }

  private restore(): void {
    if (!this.storage) return;
    try {
      const raw = this.storage.get();
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        this.items = parsed;
      }
    } catch {
      this.items = [];
    }
  }

  startTimer(id: string, label: string, durationSec: number, recipeTitle = ""): TimerItem {
    const safeDuration = Math.max(1, Math.round(durationSec));
    const now = this.nowFn();
    const existingIdx = this.items.findIndex((t) => t.id === id);

    const item: TimerItem = {
      id,
      label,
      recipeTitle,
      durationSec: safeDuration,
      targetTimestamp: now + safeDuration * 1000,
      remainingSec: safeDuration,
      status: "running",
      notified: false,
    };

    if (existingIdx >= 0) {
      this.items[existingIdx] = item;
    } else {
      this.items.push(item);
    }
    this.persist();
    return { ...item };
  }

  pauseTimer(id: string): void {
    this.recompute();
    const item = this.items.find((t) => t.id === id);
    if (!item || item.status !== "running") return;
    item.status = "paused";
    item.targetTimestamp = 0;
    this.persist();
  }

  resumeTimer(id: string): void {
    const item = this.items.find((t) => t.id === id);
    if (!item || item.status !== "paused") return;
    item.targetTimestamp = this.nowFn() + Math.max(1, item.remainingSec) * 1000;
    item.status = "running";
    item.notified = false;
    this.persist();
  }

  removeTimer(id: string): void {
    this.items = this.items.filter((t) => t.id !== id);
    this.persist();
  }

  clearAll(): void {
    this.items = [];
    this.persist();
  }

  private recompute(): void {
    const now = this.nowFn();
    let changed = false;
    for (const item of this.items) {
      if (item.status === "running") {
        const rem = Math.max(0, Math.ceil((item.targetTimestamp - now) / 1000));
        if (rem !== item.remainingSec) {
          item.remainingSec = rem;
          changed = true;
        }
        if (rem <= 0) {
          item.status = "finished";
          changed = true;
        }
      }
    }
    if (changed) {
      this.persist();
    }
  }

  getSnapshot(): TimerItem[] {
    this.recompute();
    return this.items.map((item) => ({ ...item }));
  }

  consumeFinished(): TimerItem[] {
    this.recompute();
    const newlyFinished: TimerItem[] = [];
    let changed = false;
    for (const item of this.items) {
      if (item.status === "finished" && !item.notified) {
        item.notified = true;
        newlyFinished.push({ ...item });
        changed = true;
      }
    }
    if (changed) {
      this.persist();
    }
    return newlyFinished;
  }
}
