import type { Overview } from "@/api/types";

const DAY_MS = 86_400_000;

/**
 * The API lists only the days that had activity; the chart shows every day
 * of the period (30 by default) so quiet days appear as gaps, not as nothing.
 */
export function fillDays(
  days: Overview["daily_activity"],
  count: number,
  today: string,
): Overview["daily_activity"] {
  const byDay = new Map(days.map((day) => [day.day, day]));
  const end = Date.parse(`${today}T00:00:00Z`);
  return Array.from({ length: count }, (_, index) => {
    const day = new Date(end - (count - 1 - index) * DAY_MS).toISOString().slice(0, 10);
    return byDay.get(day) ?? { day, active_users: 0, events: 0 };
  });
}
