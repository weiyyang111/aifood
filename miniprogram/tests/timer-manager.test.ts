import assert from "node:assert/strict";
import test from "node:test";
import { formatSeconds, TimerManager } from "../utils/timer-manager";

test("TimerManager resists background sleep drift using absolute timestamps", () => {
  let fakeNow = 1_000_000;
  let savedRaw = "";

  const manager = new TimerManager({
    nowFn: () => fakeNow,
    storage: {
      get: () => savedRaw,
      set: (v: string) => {
        savedRaw = v;
      },
    },
  });

  manager.startTimer("t1", "番茄豆腐汤·灶具1", 480, "番茄豆腐蛋汤");
  manager.startTimer("t2", "肉丝腌制·备菜台", 300, "青椒肉丝");

  // Simulate app backgrounded for 310 seconds (setInterval paused)
  fakeNow += 310_000;

  const snap = manager.getSnapshot();
  assert.equal(snap[0].remainingSec, 170);
  assert.equal(snap[0].status, "running");
  assert.equal(snap[1].remainingSec, 0);
  assert.equal(snap[1].status, "finished");

  // Completion notification fires exactly once
  const firstFinished = manager.consumeFinished();
  assert.equal(firstFinished.length, 1);
  assert.equal(firstFinished[0].id, "t2");

  const secondFinished = manager.consumeFinished();
  assert.equal(secondFinished.length, 0);
});

test("TimerManager pause and resume preserve remaining seconds accurately", () => {
  let fakeNow = 500_000;
  const manager = new TimerManager({ nowFn: () => fakeNow });

  manager.startTimer("t_pause", "蒸蛋", 120);
  fakeNow += 30_000;
  manager.pauseTimer("t_pause");

  // Time passes while paused -> remainingSec must stay 90
  fakeNow += 60_000;
  let snap = manager.getSnapshot();
  assert.equal(snap[0].status, "paused");
  assert.equal(snap[0].remainingSec, 90);

  manager.resumeTimer("t_pause");
  fakeNow += 40_000;
  snap = manager.getSnapshot();
  assert.equal(snap[0].status, "running");
  assert.equal(snap[0].remainingSec, 50);
  assert.equal(formatSeconds(50), "00:50");
  assert.equal(formatSeconds(125), "02:05");
});
