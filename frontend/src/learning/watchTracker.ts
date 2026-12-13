/**
 * Turns the events of a <video> element into "watched segments".
 *
 * The browser plays a video by advancing `currentTime`, firing `timeupdate`
 * about four times a second. As long as each new time follows the previous
 * one closely, the learner is watching continuously: one segment grows.
 * A jump (seek, or a gap after the tab slept) closes the segment and starts
 * a new one. Segments are sent to the API in small reports; the server
 * merges them, so sending a second twice never counts it twice.
 *
 * This class knows nothing about React or the network: it is fed times and
 * calls `send`, which makes every case easy to test.
 */

import type { WatchReport } from "@/api/types";

/** Larger steps between two `timeupdate` are jumps, not playback (2x speed included). */
export const MAX_STEP_SECONDS = 2;
/** While playing, report at least this often. */
export const REPORT_INTERVAL_MS = 15_000;

export type SendReport = (report: WatchReport, keepalive: boolean) => Promise<void>;

export class WatchTracker {
  readonly sessionId: string;
  private start: number | null = null;
  private last = 0;
  private pending: [number, number][] = [];
  private lastSentPosition = -1;
  /** Nothing is reported before the learner plays or seeks. */
  private touched = false;

  constructor(
    private readonly send: SendReport,
    sessionId: string = crypto.randomUUID(),
  ) {
    this.sessionId = sessionId;
  }

  /** `timeupdate` (and `playing`): the playhead is at `time`. */
  progress(time: number, paused: boolean): void {
    if (paused) return;
    this.touched = true;
    if (this.start === null) {
      this.start = time;
      this.last = time;
      return;
    }
    if (time < this.last || time - this.last > MAX_STEP_SECONDS) {
      this.closeSegment();
      this.start = time;
    }
    this.last = time;
  }

  /** `seeking`: whatever was being watched stops at the last known time. */
  seeking(): void {
    this.touched = true;
    this.closeSegment();
  }

  /** `pause`: record up to `time`, then report. */
  pause(time: number): void {
    this.progress(time, false);
    this.closeSegment();
    this.flush(time);
  }

  /** `ended`: report, marking the end. */
  ended(time: number): void {
    this.progress(time, false);
    this.closeSegment();
    this.flush(time, { ended: true });
  }

  /**
   * Send what was watched since the last report. While playing, the open
   * segment is cut at the current time and continues from there.
   */
  flush(position: number, options: { ended?: boolean; keepalive?: boolean } = {}): void {
    // Opening a lesson and leaving it without playing must not move the
    // saved position (it would overwrite where the learner stopped last time).
    if (!this.touched) return;
    if (this.start !== null && this.last > this.start) {
      this.pending.push([this.start, this.last]);
      this.start = this.last;
    }
    const moved = Math.abs(position - this.lastSentPosition) >= 1;
    if (this.pending.length === 0 && !options.ended && !moved) return;

    const segments = this.pending;
    this.pending = [];
    this.lastSentPosition = position;
    const report: WatchReport = {
      session_id: this.sessionId,
      segments,
      position,
      ended: options.ended ?? false,
    };
    this.send(report, options.keepalive ?? false).catch(() => {
      // Not delivered (network): keep the segments for the next report.
      // The server merges intervals, so a later duplicate costs nothing.
      this.pending = [...segments, ...this.pending];
      this.lastSentPosition = -1;
    });
  }

  private closeSegment(): void {
    if (this.start !== null && this.last > this.start) {
      this.pending.push([this.start, this.last]);
    }
    this.start = null;
  }
}
