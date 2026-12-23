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

export type LessonKind = "video" | "document" | "text" | "quiz";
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
  /** Quiz lessons only. */
  quiz: QuizView | null;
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

// --- Quizzes (app/schemas/quiz.py) ------------------------------------------

export interface QuizView {
  pass_percent: number;
  questions: {
    id: string;
    prompt: string;
    multiple: boolean;
    options: { id: string; text: string }[];
  }[];
  attempts: number;
  best_percent: number | null;
  passed: boolean;
}

export interface QuizResult {
  score: number;
  max_score: number;
  percent: number;
  pass_percent: number;
  passed: boolean;
  /** False when an author tries their own quiz. */
  recorded: boolean;
  questions: {
    question_id: string;
    correct: boolean;
    selected: string[];
    correct_options: string[];
    explanation: string;
  }[];
  attempts: number;
  best_percent: number | null;
  course_progress: CourseProgress | null;
}

export interface QuizOptionEdit {
  text: string;
  correct: boolean;
}

export interface QuizQuestionEdit {
  prompt: string;
  explanation: string;
  multiple: boolean;
  options: QuizOptionEdit[];
}

export interface QuizEdit {
  pass_percent: number;
  questions: QuizQuestionEdit[];
}

export interface StudioQuiz {
  lesson_id: string;
  pass_percent: number;
  questions: (QuizQuestionEdit & { id: string; options: (QuizOptionEdit & { id: string })[] })[];
  attempt_count: number;
}

// --- Studio (app/schemas/course.py, media.py) ----------------------------------

export interface StudioLesson {
  id: string;
  title: string;
  kind: LessonKind;
  position: number;
  body: string;
  duration_seconds: number | null;
  estimated_minutes: number | null;
  updated_at: string;
  media: MediaInfo | null;
  pass_percent: number | null;
}

export interface StudioModule {
  id: string;
  title: string;
  description: string;
  position: number;
  lessons: StudioLesson[];
}

export interface StudioCourse {
  id: string;
  slug: string;
  title: string;
  summary: string;
  description: string;
  topic: string;
  level: LearnerLevel;
  tags: string[];
  status: CourseStatus;
  owner: UserPublic;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  modules: StudioModule[];
  enrollment_count: number;
  /** False once published: modules, lessons and the course can no longer be deleted. */
  structure_deletable: boolean;
}

export interface StudioCourseListItem {
  id: string;
  slug: string;
  title: string;
  status: CourseStatus;
  owner: UserPublic;
  lesson_count: number;
  enrollment_count: number;
  updated_at: string;
}

export interface CourseFields {
  title: string;
  summary: string;
  description: string;
  topic: string;
  level: LearnerLevel;
  tags: string[];
}

export interface UploadTicket {
  asset_id: string;
  upload_url: string;
  fields: Record<string, string>;
  expires_at: string;
}

// --- Analytics (app/schemas/analytics.py) -----------------------------------------

export interface LessonStats {
  id: string;
  title: string;
  kind: LessonKind;
  order: number;
  viewers: number;
  completions: number;
  completion_rate: number;
  average_watched_percent: number | null;
  useful: number;
  not_useful: number;
}

export interface CourseAnalytics {
  course_id: string;
  title: string;
  enrolled: number;
  completed: number;
  completion_rate: number;
  average_progress: number;
  active_learners_7_days: number;
  active_learners_30_days: number;
  favorites: number;
  lessons: LessonStats[];
}

export interface Heatmap {
  lesson_id: string;
  duration_seconds: number;
  bucket_seconds: number;
  learners: number;
  counts: number[];
}

export interface Overview {
  users: number;
  published_courses: number;
  enrollments: number;
  completed_enrollments: number;
  active_users_7_days: number;
  daily_activity: { day: string; active_users: number; events: number }[];
  top_searches: { query: string; count: number; without_results: number }[];
}

// --- Administration (app/schemas/user.py) -----------------------------------------

export interface AdminUser extends CurrentUser {
  is_active: boolean;
  updated_at: string;
}

// --- Recommendations (step 9) -------------------------------------------------------

export type RecommendationSurface = "dashboard" | "similar";

export interface RecommendedCourse {
  course: CourseSummary;
  /** Only comparable within one list. */
  score: number;
  /** Why, in French. */
  reason: string;
  /** Added by popularity to complete a short list. */
  filled: boolean;
}

export interface RecommendationList {
  algorithm: string;
  effective_algorithm: string;
  /** Why the configured algorithm was replaced, if it was. */
  fallback: string | null;
  items: RecommendedCourse[];
}

export interface SimilarCourses {
  algorithm: string;
  items: CourseSummary[];
}

export type ParameterValue = number | string;

export interface ParameterSpec {
  label: string;
  help: string;
  kind: "number" | "integer" | "choice";
  default: ParameterValue;
  minimum: number | null;
  maximum: number | null;
  choices: { value: string; label: string }[];
}

export type FamilyId = "baselines" | "content" | "collaborative" | "rules" | "hybrid";

export interface AlgorithmFamily {
  id: FamilyId;
  name: string;
  description: string;
}

export interface AlgorithmInfo {
  id: string;
  name: string;
  family: FamilyId;
  summary: string;
  steps: string[];
  formula: string;
  limitations: string[];
  parameters: Record<string, ParameterSpec>;
  semantic: boolean;
  personalised: boolean;
  original: boolean;
  version: string;
  available: boolean;
}

export interface AlgorithmDetail extends AlgorithmInfo {
  sources: { path: string; content: string }[];
}

export type ModelState = "not_installed" | "not_prepared" | "loading" | "ready" | "error";

export interface ModelStatus {
  state: ModelState;
  model: string;
  revision: string;
  error: string | null;
}

export interface RecommenderConfig {
  algorithm: string;
  parameters: Record<string, ParameterValue>;
  updated_at: string | null;
}

export interface LabCatalogue {
  families: AlgorithmFamily[];
  algorithms: AlgorithmInfo[];
  model: ModelStatus | null;
  settings: RecommenderConfig;
}

export type HistoryRelation = "enrolled" | "completed" | "favorite";

export interface PreviewRequest {
  interests: string[];
  history: { course_id: string; relation: HistoryRelation }[];
  parameters: Record<string, ParameterValue>;
  limit: number;
  fill: boolean;
}

export interface PreviewEntry {
  course_id: string;
  slug: string;
  title: string;
  topic: string;
  score: number;
  reason: string;
  details: Record<string, number>;
  filled: boolean;
}

export interface PreviewResult {
  algorithm: string;
  effective_algorithm: string;
  fallback: string | null;
  parameters: Record<string, ParameterValue>;
  elapsed_ms: number;
  metadata: Record<string, unknown>;
  catalogue_size: number;
  candidate_count: number;
  entries: PreviewEntry[];
}
