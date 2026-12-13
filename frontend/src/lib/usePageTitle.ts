import { useEffect } from "react";

import { APP_NAME } from "./labels";

/**
 * Set the browser tab's title. Screen readers announce it after navigation,
 * and it names the page in history and bookmarks.
 */
export function usePageTitle(title: string | null): void {
  useEffect(() => {
    document.title = title ? `${title} · ${APP_NAME}` : APP_NAME;
  }, [title]);
}
