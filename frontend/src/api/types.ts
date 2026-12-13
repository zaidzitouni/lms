/**
 * TypeScript mirrors of the backend's response schemas (app/schemas/*.py).
 * Field names stay in English, exactly as the API sends them.
 */

export type UserRole = "learner" | "instructor" | "admin";
export type LearnerLevel = "beginner" | "intermediate" | "advanced";

export interface UserPublic {
  id: string;
  display_name: string;
}

/** The logged-in user, from `GET /api/me`. */
export interface CurrentUser extends UserPublic {
  email: string;
  role: UserRole;
  level: LearnerLevel | null;
  interests: string[];
  created_at: string;
  last_login_at: string | null;
}

export interface MessageResponse {
  detail: string;
}

// --- Requests -------------------------------------------------------------

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  display_name: string;
  password: string;
}

export interface ProfileUpdate {
  display_name?: string;
  level?: LearnerLevel | null;
  interests?: string[];
}

export interface PasswordChange {
  current_password: string;
  new_password: string;
}

export interface PasswordResetConfirm {
  token: string;
  new_password: string;
}

// --- Learning domain (app/schemas/course.py, media.py) ----------------------

export type LessonKind = "video" | "document" | "text";
export type CourseStatus = "draft" | "published" | "archived";
export type CatalogueSort = "relevance" | "recent" | "title";

export interface Page<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export interface CourseProgress {
  completed_lessons: number;
  total_lessons: number;
  /** Rounded down: 100 means every lesson is completed. */
  percent: number;
  /** Set the first time every lesson was completed (a milestone). */
  completed_at: string | null;
}

export interface CourseSummary {
  id: string;
  slug: string;
  title: string;
  summary: string;
  topic: string;
  level: LearnerLevel;
  tags: string[];
  status: CourseStatus;
  owner: UserPublic;
  module_count: number;
  lesson_count: number;
  total_minutes: number;
  published_at: string | null;
  /** `null` for visitors. */
  enrolled: boolean | null;
  /** `null` for visitors. */
  favorite: boolean | null;
}

export interface LessonOutline {
  id: string;
  title: string;
  kind: LessonKind;
  position: number;
  duration_seconds: number | null;
  estimated_minutes: number | null;
  /** `null` unless the viewer is enrolled. */
  completed: boolean | null;
}

export interface ModuleOutline {
  id: string;
  title: string;
  description: string;
  position: number;
  lessons: LessonOutline[];
}

export interface CourseDetail extends CourseSummary {
  description: string;
  modules: ModuleOutline[];
  can_edit: boolean;
  progress: CourseProgress | null;
}

export interface MyCourse {
  course: CourseSummary;
  enrolled_at: string;
  progress: CourseProgress;
}

export interface EnrollmentResponse {
  course_id: string;
  enrolled_at: string;
  progress: CourseProgress;
}

export interface MediaInfo {
  id: string;
  content_type: string;
  original_filename: string;
  size_bytes: number;
  duration_seconds: number | null;
  verified_at: string | null;
}

export interface LessonDetail {
  id: string;
  title: string;
  kind: LessonKind;
  /** Markdown. */
  body: string;
  duration_seconds: number | null;
  estimated_minutes: number | null;
  course: { id: string; slug: string; title: string };
  module: { id: string; title: string };
  previous_lesson_id: string | null;
  next_lesson_id: string | null;
  /** `null` when an author previews without being enrolled. */
  completed: boolean | null;
  media: MediaInfo | null;
  /** Videos, enrolled learners only. */
  watched_percent: number | null;
  resume_position_seconds: number | null;
  /** "Was this lesson useful?": true, false, or no answer. */
  feedback: boolean | null;
}

/** A temporary signed address of a lesson's file in object storage. */
export interface MediaLink {
  url: string;
  expires_at: string;
  content_type: string;
  filename: string;
  size_bytes: number;
}

// --- Activity (app/schemas/activity.py) -------------------------------------

export interface WatchReport {
  session_id: string;
  /** [start, end] in seconds, played since the previous report. */
  segments: [number, number][];
  position: number;
  ended: boolean;
}

export interface WatchState {
  watched_seconds: number;
  duration_seconds: number | null;
  watched_percent: number | null;
  last_position_seconds: number;
  completed: boolean;
  course_progress: CourseProgress | null;
}
