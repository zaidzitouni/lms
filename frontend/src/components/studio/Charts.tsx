import type { Heatmap, Overview } from "@/api/types";
import { formatClock } from "@/lib/labels";
import { fillDays } from "@/studio/chartData";
import styles from "@/pages/studio/Studio.module.css";

/**
 * Two small SVG charts, drawn by hand: a library would weigh more than the
 * whole studio for two bar charts. Each chart has a text alternative
 * (`<title>` plus a summary sentence) so it is not only visual.
 */

const WIDTH = 640;
const HEIGHT = 180;
const PAD = { top: 22, right: 8, bottom: 24, left: 36 };

function Axis({ max, unit }: { max: number; unit: string }) {
  const y = (value: number) => PAD.top + (HEIGHT - PAD.top - PAD.bottom) * (1 - value / max);
  return (
    <g fontSize="11" fill="currentColor" opacity="0.7">
      {(max >= 2 ? [0, Math.round(max / 2), max] : [0, max]).map((value) => (
        <g key={value}>
          <line
            x1={PAD.left}
            x2={WIDTH - PAD.right}
            y1={y(value)}
            y2={y(value)}
            stroke="currentColor"
            opacity="0.2"
          />
          <text x={PAD.left - 4} y={y(value) + 4} textAnchor="end">
            {value}
          </text>
        </g>
      ))}
      <text x={PAD.left} y={PAD.top - 10} fontSize="10">
        {unit}
      </text>
    </g>
  );
}

/** How many learners watched each slice of a video. */
export function HeatmapChart({ heatmap, title }: { heatmap: Heatmap; title: string }) {
  const max = Math.max(1, ...heatmap.counts);
  const plotWidth = WIDTH - PAD.left - PAD.right;
  const plotHeight = HEIGHT - PAD.top - PAD.bottom;
  const barWidth = plotWidth / Math.max(1, heatmap.counts.length);
  const peak = heatmap.counts.indexOf(Math.max(...heatmap.counts));
  const lowAfterStart = heatmap.counts.findIndex((count, index) => index > 0 && count < max / 2);

  return (
    <figure>
      <svg
        className={styles.chart}
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-labelledby="heatmap-title"
      >
        <title id="heatmap-title">{`Carte de visionnage : ${title}`}</title>
        <Axis max={max} unit="apprenants" />
        {heatmap.counts.map((count, index) => {
          const height = (plotHeight * count) / max;
          const start = index * heatmap.bucket_seconds;
          return (
            <rect
              key={start}
              x={PAD.left + index * barWidth + 1}
              y={PAD.top + plotHeight - height}
              width={Math.max(1, barWidth - 2)}
              height={height}
              fill="var(--color-primary)"
            >
              <title>{`${formatClock(start)} : ${String(count)} apprenant${count > 1 ? "s" : ""}`}</title>
            </rect>
          );
        })}
        <g fontSize="11" fill="currentColor" opacity="0.7">
          <text x={PAD.left} y={HEIGHT - 6}>
            0:00
          </text>
          <text x={WIDTH - PAD.right} y={HEIGHT - 6} textAnchor="end">
            {formatClock(heatmap.duration_seconds)}
          </text>
        </g>
      </svg>
      <figcaption className={styles.muted}>
        {heatmap.learners === 0
          ? "Personne n’a encore regardé cette vidéo."
          : `${String(heatmap.learners)} apprenant${heatmap.learners > 1 ? "s" : ""}. Passage le plus regardé vers ${formatClock(peak * heatmap.bucket_seconds)}${
              lowAfterStart > 0
                ? ` ; moins de la moitié des spectateurs à partir de ${formatClock(lowAfterStart * heatmap.bucket_seconds)}.`
                : "."
            }`}
      </figcaption>
    </figure>
  );
}

const DAY = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" });

/** Active users per day over the period. */
export function ActivityChart({
  days: activeDays,
  period = 30,
}: {
  days: Overview["daily_activity"];
  period?: number;
}) {
  // Days are UTC dates on the server side, so "today" is the UTC date too.
  const days = fillDays(activeDays, period, new Date().toISOString().slice(0, 10));
  const max = Math.max(1, ...days.map((day) => day.active_users));
  const plotWidth = WIDTH - PAD.left - PAD.right;
  const plotHeight = HEIGHT - PAD.top - PAD.bottom;
  const barWidth = plotWidth / Math.max(1, days.length);
  const total = days.reduce((sum, day) => sum + day.events, 0);
  const label = (iso: string) => DAY.format(new Date(`${iso}T12:00:00`));
  const first = days[0];
  const last = days.at(-1);

  return (
    <figure>
      <svg
        className={styles.chart}
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-labelledby="activity-title"
      >
        <title id="activity-title">Utilisateurs actifs par jour</title>
        <Axis max={max} unit="actifs" />
        {days.map((day, index) => {
          const height = (plotHeight * day.active_users) / max;
          return (
            <rect
              key={day.day}
              x={PAD.left + index * barWidth + 1}
              y={PAD.top + plotHeight - height}
              width={Math.max(1, barWidth - 2)}
              height={height}
              fill="var(--color-primary)"
            >
              <title>{`${label(day.day)} : ${String(day.active_users)} actif${day.active_users > 1 ? "s" : ""}, ${String(day.events)} événement${day.events > 1 ? "s" : ""}`}</title>
            </rect>
          );
        })}
        {first && last && (
          <g fontSize="11" fill="currentColor" opacity="0.7">
            <text x={PAD.left} y={HEIGHT - 6}>
              {label(first.day)}
            </text>
            <text x={WIDTH - PAD.right} y={HEIGHT - 6} textAnchor="end">
              {label(last.day)}
            </text>
          </g>
        )}
      </svg>
      <figcaption className={styles.muted}>
        {`${String(total)} événement${total > 1 ? "s" : ""} sur la période ; au plus ${String(max)} utilisateur${max > 1 ? "s" : ""} actif${max > 1 ? "s" : ""} un même jour.`}
      </figcaption>
    </figure>
  );
}
