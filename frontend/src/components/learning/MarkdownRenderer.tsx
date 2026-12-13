import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import styles from "./Markdown.module.css";

/**
 * Text lessons and course descriptions are written in Markdown by
 * instructors. react-markdown turns Markdown into React elements, never into
 * an HTML string, so:
 *
 * - raw HTML in a lesson (`<script>`, `<img onerror=...>`) is *not*
 *   interpreted: it is shown as plain text;
 * - link addresses are filtered (`javascript:` links are emptied).
 *
 * The content therefore cannot run code in a learner's browser, even if an
 * author's account were compromised.
 */

const components: Components = {
  // The page's own title is the only <h1>. An author's "# Title" becomes a
  // section heading (<h2>), so the document outline never has two <h1>; the
  // other levels are kept, so no level is skipped.
  h1: ({ children }) => <h2>{children}</h2>,
  // External links open in a new tab, without giving it access to this page.
  a: ({ href, children }) =>
    href?.startsWith("http") ? (
      <a href={href} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    ) : (
      <a href={href}>{children}</a>
    ),
};

export default function MarkdownRenderer({ children }: { children: string }) {
  return (
    <div className={styles.markdown}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
