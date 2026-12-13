import { describe, expect, it, vi } from "vitest";

import type { WatchReport } from "@/api/types";

import { WatchTracker } from "./watchTracker";

function setup(fail = false) {
  const reports: { report: WatchReport; keepalive: boolean }[] = [];
  const send = vi.fn((report: WatchReport, keepalive: boolean) => {
    reports.push({ report, keepalive });
    return fail ? Promise.reject(new Error("offline")) : Promise.resolve();
  });
  return { tracker: new WatchTracker(send, "s1"), reports, send };
}

/** Simulate `timeupdate` every quarter second from `from` to `to`. */
function play(tracker: WatchTracker, from: number, to: number) {
  for (let time = from; time <= to + 1e-9; time += 0.25) tracker.progress(time, false);
}

describe("WatchTracker", () => {
  it("reports one continuous segment on pause", () => {
    const { tracker, reports } = setup();
    play(tracker, 0, 12);
    tracker.pause(12);
    expect(reports).toEqual([
      {
        report: { session_id: "s1", segments: [[0, 12]], position: 12, ended: false },
        keepalive: false,
      },
    ]);
  });

  it("cuts the segment at a seek", () => {
    const { tracker, reports } = setup();
    play(tracker, 0, 10);
    tracker.seeking();
    play(tracker, 60, 70);
    tracker.pause(70);
    expect(reports[0]?.report.segments).toEqual([
      [0, 10],
      [60, 70],
    ]);
  });

  it("treats a jump without a seek event as a new segment", () => {
    const { tracker, reports } = setup();
    play(tracker, 0, 5);
    play(tracker, 30, 35); // e.g. keyboard shortcut, or the tab slept
    tracker.flush(35);
    expect(reports[0]?.report.segments).toEqual([
      [0, 5],
      [30, 35],
    ]);
  });

  it("reports periodically while playing, continuing the segment", () => {
    const { tracker, reports } = setup();
    play(tracker, 0, 15);
    tracker.flush(15);
    play(tracker, 15.25, 30);
    tracker.flush(30, { keepalive: true });
    expect(reports.map((item) => item.report.segments)).toEqual([[[0, 15]], [[15, 30]]]);
    expect(reports[1]?.keepalive).toBe(true);
  });

  it("ignores time updates while paused and sends nothing new", () => {
    const { tracker, send } = setup();
    play(tracker, 0, 4);
    tracker.pause(4);
    tracker.progress(4, true);
    tracker.flush(4);
    expect(send).toHaveBeenCalledTimes(1);
  });

  it("marks the end of the video", () => {
    const { tracker, reports } = setup();
    play(tracker, 90, 100);
    tracker.ended(100);
    expect(reports[0]?.report).toMatchObject({ segments: [[90, 100]], ended: true });
  });

  it("keeps undelivered segments for the next report", async () => {
    const { tracker, reports } = setup(true);
    play(tracker, 0, 10);
    tracker.pause(10);
    await Promise.resolve(); // let the rejection be handled
    await Promise.resolve();
    play(tracker, 10.25, 20);
    tracker.pause(20);
    expect(reports[1]?.report.segments).toEqual([
      [0, 10],
      [10.25, 20],
    ]);
  });

  it("sends nothing if the learner neither played nor sought", () => {
    const { tracker, send } = setup();
    tracker.flush(0, { keepalive: true }); // e.g. leaving the page at once
    tracker.progress(12, true); // paused: not playback
    tracker.flush(12);
    expect(send).not.toHaveBeenCalled();
  });

  it("reports a new position even without watching (resume after a seek)", () => {
    const { tracker, reports } = setup();
    tracker.seeking();
    tracker.flush(42);
    expect(reports[0]?.report).toMatchObject({ segments: [], position: 42 });
  });
});
