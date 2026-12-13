import { lazy, Suspense } from "react";

import { Loading } from "@/components/ui/Loading";

/*
 * The Markdown renderer and its parser weigh about 200 kB of JavaScript,
 * needed only on course and lesson pages. `lazy` puts them in a separate
 * file that the browser downloads the first time a Markdown text is shown;
 * other pages (catalogue, login, account...) load faster without it.
 */
const MarkdownRenderer = lazy(() => import("./MarkdownRenderer"));

export function Markdown({ children }: { children: string }) {
  return (
    <Suspense fallback={<Loading label="Chargement du contenu…" />}>
      <MarkdownRenderer>{children}</MarkdownRenderer>
    </Suspense>
  );
}
