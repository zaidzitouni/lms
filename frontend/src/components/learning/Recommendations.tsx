import { Link } from "react-router";

import { recordClick } from "@/api/recommendations";
import type { CourseSummary, RecommendationSurface } from "@/api/types";
import { useCurrentUser } from "@/auth/session";
import { CourseCard } from "@/components/learning/CourseCard";
import { useMyRecommendations, useSimilarCourses } from "@/recommendations/queries";

import styles from "./Recommendations.module.css";

/** Fire and forget: a lost click must never stop the learner. */
function track(
  courseId: string,
  algorithm: string,
  position: number,
  surface: RecommendationSurface,
) {
  recordClick({ course_id: courseId, algorithm, position, surface }).catch(() => undefined);
}

/**
 * "Recommandé pour vous" on the learner's home page. Each card says why it
 * is there; when the configured algorithm could not personalise (no
 * interests, nothing followed yet), the server says why and we suggest
 * completing the profile.
 */
export function RecommendedForYou() {
  const { user } = useCurrentUser();
  const recommendations = useMyRecommendations(6, user !== null);

  if (!user || recommendations.isPending || recommendations.isError) return null;
  const { items, fallback, algorithm } = recommendations.data;
  if (items.length === 0) return null;

  return (
    <section aria-labelledby="recommended-title" className={styles.section}>
      <h2 id="recommended-title">Recommandé pour vous</h2>
      {fallback && (
        <p className={styles.note}>
          {fallback}{" "}
          {user.interests.length === 0 && (
            <Link to="/mon-compte">Indiquer mes centres d’intérêt</Link>
          )}
        </p>
      )}
      <div className={styles.grid}>
        {items.map((item, position) => (
          <CourseCard
            key={item.course.id}
            course={item.course}
            heading="h3"
            onOpen={() => {
              track(item.course.id, algorithm, position, "dashboard");
            }}
            footer={<p className={styles.reason}>{item.reason}</p>}
          />
        ))}
      </div>
    </section>
  );
}

/** "Cours similaires" at the bottom of a course page; nothing if none is close. */
export function SimilarCourses({ course }: { course: Pick<CourseSummary, "id"> }) {
  const similar = useSimilarCourses(course.id);
  const { user } = useCurrentUser();
  if (!similar.data || similar.data.items.length === 0) return null;
  const { algorithm, items } = similar.data;

  return (
    <section aria-labelledby="similar-title" className={styles.section}>
      <h2 id="similar-title">Cours similaires</h2>
      <div className={styles.grid}>
        {items.map((item, position) => (
          <CourseCard
            key={item.id}
            course={item}
            heading="h3"
            onOpen={
              user
                ? () => {
                    track(item.id, algorithm, position, "similar");
                  }
                : undefined
            }
          />
        ))}
      </div>
    </section>
  );
}
