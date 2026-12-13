/** Endpoints of the account: authentication and "my profile". */

import { ApiError, api } from "./client";
import type {
  CurrentUser,
  LoginRequest,
  MessageResponse,
  PasswordChange,
  PasswordResetConfirm,
  ProfileUpdate,
  RegisterRequest,
} from "./types";

/** The logged-in user, or `null` for a visitor (a 401 is not an error here). */
export async function fetchCurrentUser(signal?: AbortSignal): Promise<CurrentUser | null> {
  try {
    return await api.get<CurrentUser>("/me", signal);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export const login = (data: LoginRequest) => api.post<CurrentUser>("/auth/login", data);
export const register = (data: RegisterRequest) => api.post<CurrentUser>("/auth/register", data);
export const logout = () => api.post<undefined>("/auth/logout");

export const requestPasswordReset = (email: string) =>
  api.post<MessageResponse>("/auth/password-reset", { email });
export const confirmPasswordReset = (data: PasswordResetConfirm) =>
  api.post<undefined>("/auth/password-reset/confirm", data);

export const updateProfile = (changes: ProfileUpdate) => api.patch<CurrentUser>("/me", changes);
export const changePassword = (data: PasswordChange) => api.put<undefined>("/me/password", data);
export const logoutOtherDevices = () => api.delete("/me/sessions");

/** Delete the account (the password is asked again). */
export const deleteAccount = (password: string) => api.delete("/me", { password });

/** A plain link downloads the file: GET requests carry the session cookie. */
export const PERSONAL_DATA_URL = "/api/me/export";
