/**
 * The login page receives the page to return to in its address:
 * `/connexion?suite=/mon-compte`. That value comes from the URL, so anyone can
 * craft a link such as `/connexion?suite=https://evil.example`. Following it
 * blindly after login would send the user to a fake site that looks like the
 * next step of ours (an "open redirect"). Only paths of this site are kept.
 */

export const NEXT_PARAM = "suite";

export function safeNextPath(value: string | null | undefined, fallback = "/"): string {
  if (!value) return fallback;
  // "/x" is a path of this site; "//evil.example" and "/\evil.example" are
  // read by browsers as another host.
  if (!value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return fallback;
  }
  // Control characters (including tab and newline, which browsers strip out
  // of URLs) could smuggle a different meaning past the checks above.
  for (const char of value) {
    const code = char.charCodeAt(0);
    if (code < 32 || code === 127) return fallback;
  }
  return value;
}

/** Login address that comes back to `path` afterwards. */
export function loginPathFor(path: string): string {
  return path === "/" ? "/connexion" : `/connexion?${NEXT_PARAM}=${encodeURIComponent(path)}`;
}
