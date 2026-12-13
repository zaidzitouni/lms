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
