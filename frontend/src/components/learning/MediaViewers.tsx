/**
 * Players for the files stored in MinIO.
 *
 * The browser reads the file *directly from object storage* through a signed
 * address valid for a limited time (two hours by default, Part 4). The API
 * only hands out the address, after checking that the user may read the
 * lesson.
 */

import { useRef, useState } from "react";

import type { MediaInfo } from "@/api/types";
import { Alert } from "@/components/ui/Alert";
import { Loading } from "@/components/ui/Loading";
import { useMediaLink } from "@/learning/queries";
import { formatBytes } from "@/lib/labels";

import styles from "./MediaViewers.module.css";

const RENEWAL_GUARD_MS = 60_000;
const UNPLAYABLE =
  "Cette vidéo ne peut pas être lue pour le moment. Rechargez la page ou réessayez plus tard.";

/**
 * A video player that survives the expiry of its signed address.
 *
 * A <video> element does not download a file once: it keeps requesting byte
 * ranges as the learner plays and seeks, and each request must carry a valid
 * signature. When the address expires (say, after a long pause), the next
 * range request is refused and the element fires `error`. The player then
 * asks the API for a fresh address and resumes at the same second.
 */
export function VideoPlayer({ lessonId, title }: { lessonId: string; title: string }) {
  const link = useMediaLink(lessonId, true);
  const videoRef = useRef<HTMLVideoElement>(null);
  const resume = useRef<{ time: number; playing: boolean } | null>(null);
  const lastRenewal = useRef(0);
  const [broken, setBroken] = useState(false);

  if (link.isPending) return <Loading label="Chargement de la vidéo…" />;
  if (link.isError) return <MediaError message={link.error.message} />;
  if (broken) return <MediaError message={UNPLAYABLE} />;
  const { url } = link.data;

  function handleError() {
    const video = videoRef.current;
    if (!video) return;
    // An expired address fails hours after the previous renewal. A failure
    // right after one means the file itself cannot be played: stop there,
    // instead of asking for new addresses in an endless loop.
    const now = Date.now();
    if (now - lastRenewal.current < RENEWAL_GUARD_MS) {
      setBroken(true);
      return;
    }
    lastRenewal.current = now;
    resume.current = { time: video.currentTime, playing: !video.paused };
    void link.refetch();
  }

  function handleLoadedMetadata() {
    const video = videoRef.current;
    const saved = resume.current;
    if (!video || !saved) return;
    resume.current = null;
    video.currentTime = saved.time;
    if (saved.playing) void video.play().catch(() => undefined);
  }

  return (
    <figure className={styles.figure}>
      <video
        ref={videoRef}
        key={url}
        className={styles.video}
        src={url}
        controls
        preload="metadata"
        playsInline
        aria-label={`Vidéo : ${title}`}
        onError={handleError}
        onLoadedMetadata={handleLoadedMetadata}
      >
        Votre navigateur ne peut pas lire cette vidéo.
      </video>
      {/* This query refetches only when handleError asks for a new address. */}
      {link.isFetching && <figcaption className={styles.note}>Reconnexion à la vidéo…</figcaption>}
    </figure>
  );
}

/**
 * A PDF shown with the browser's own viewer, plus a link to open it in a
 * new tab. Mobile browsers often cannot display a PDF inside a page, so the
 * link is always offered.
 */
export function DocumentViewer({
  lessonId,
  title,
  media,
}: {
  lessonId: string;
  title: string;
  media: MediaInfo;
}) {
  const link = useMediaLink(lessonId, true);
  if (link.isPending) return <Loading label="Chargement du document…" />;
  if (link.isError) return <MediaError message={link.error.message} />;

  return (
    <div className={styles.document}>
      <p className={styles.toolbar}>
        <a href={link.data.url} target="_blank" rel="noopener noreferrer">
          Ouvrir le document dans un nouvel onglet
        </a>
        <span className={styles.fileInfo}>
          {media.original_filename} · PDF · {formatBytes(media.size_bytes)}
        </span>
      </p>
      <iframe className={styles.frame} src={link.data.url} title={`Document : ${title}`} />
    </div>
  );
}

function MediaError({ message }: { message: string }) {
  return (
    <Alert tone="error" title="Fichier indisponible">
      <p>{message}</p>
    </Alert>
  );
}
