# React in this project, from zero

This guide explains the frontend (`frontend/`) for someone who has never
used React. Each idea points to a real file you can open next to it.

## 1. What runs where

```
Windows browser ──> http://localhost:5173  (Vite dev server, in WSL)
                       │  pages, JavaScript, CSS
                       └─ /api/...  forwarded to  http://localhost:8000 (FastAPI)
```

- **Vite** serves the app during development and rebuilds it instantly when
  you save a file (*hot reload*: the page updates without losing its state).
  `npm run build` produces plain static files in `frontend/dist/`.
- **The proxy** (`vite.config.ts`, `server.proxy`) forwards every `/api`
  request to FastAPI. For the browser, pages and API come from the *same
  origin*, so the session cookie is sent normally and no CORS is needed.
- **TypeScript** is JavaScript with types. `npm run typecheck` checks them;
  the browser never sees TypeScript (Vite strips the types).

## 2. Components: functions that return UI

A React **component** is a function that returns what to display, written in
**JSX**: HTML-like syntax inside TypeScript.

```tsx
function Greeting({ name }: { name: string }) {
  return <h1>Bonjour, {name}</h1>;   // {...} inserts a TypeScript value
}
// used as: <Greeting name="Léa" />
```

- The inputs (`name`) are **props**, passed like HTML attributes.
- Names of components start with a capital letter; `<h1>` is HTML,
  `<Greeting>` is ours.
- JSX uses `className` instead of `class`, and `htmlFor` instead of `for`.

Example: `src/components/ui/Button.tsx` is a button that knows how to look
"busy" while a request is running.

## 3. State: values that change over time

React draws the screen *from data*. When data changes, you don't edit the
page yourself: you change the data, and React redraws what depends on it.

```tsx
const [email, setEmail] = useState("");          // current value + setter
<input value={email} onChange={(e) => setEmail(e.target.value)} />
```

Every keystroke calls `setEmail`, React re-runs the component with the new
value, and the input shows it. This is a **controlled input**: the state is
the single truth, so submitting the form just sends the state.
See `src/pages/LoginPage.tsx`.

Functions whose name starts with `use` (`useState`, `useEffect`, ...) are
**hooks**. Rule: call them at the top of a component, never inside `if`.

## 4. Effects: doing something after drawing

`useEffect(fn, [deps])` runs `fn` after React has updated the page, and again
whenever a value in `deps` changes. Used here to set the tab title
(`src/lib/usePageTitle.ts`) and to move keyboard focus after navigation
(`src/components/layout/Layout.tsx`).

In development, `<StrictMode>` (in `src/main.tsx`) runs effects **twice** on
purpose, to reveal code that breaks when that happens. The focus logic in
`Layout.tsx` is written to survive it, and a test checks it.

## 5. Pages and addresses: React Router

`src/router.tsx` maps addresses to components:

| Address | Page |
|---|---|
| `/` | `HomePage` |
| `/connexion` | `LoginPage` |
| `/inscription` | `RegisterPage` |
| `/mot-de-passe-oublie` | `ForgotPasswordPage` |
| `/reinitialiser-mot-de-passe?token=…` | `ResetPasswordPage` (link from the e-mail) |
| `/mon-compte` | `AccountPage` (logged-in users only) |
| `/cours?q=…&niveau=…` | `CataloguePage` (the search lives in the address) |
| `/cours/:slug` | `CoursePage` (`:slug` is read with `useParams()`) |
| `/lecons/:lessonId` | `LessonPage` (logged-in users only) |
| `/mes-cours` | `MyCoursesPage` (logged-in users only) |
| anything else | `NotFoundPage` |

`Layout` draws the header and footer and shows the current page where it
places `<Outlet />`. Use `<Link to="/connexion">` for internal links: it
changes the page *without reloading*, which is what makes the app fast.

`RequireAuth` and `RequireGuest` (`src/auth/guards.tsx`) send visitors to the
login page (and back afterwards, via `?suite=`). They are for comfort only:
**the API enforces security** on every request.

## 6. Data from the server: TanStack Query

Asking the API "who is logged in?" from several components should not send
several requests, and every component should see the same answer.
TanStack Query keeps server answers in a shared **cache**:

```tsx
const { user } = useCurrentUser();   // src/auth/session.ts
// undefined: still loading · null: visitor · object: logged in
```

- `useQuery` *reads* (GET) and caches; `useMutation` *changes* (POST, PUT…).
- Logging in writes the returned user into the cache: the header, the home
  page and the guards all update at once.
- Any `401` answer anywhere clears the user (`src/lib/queryClient.ts`), so an
  expired session sends you back to the login page.

## 7. Talking to the API

All requests go through `src/api/client.ts`:

- it adds the **CSRF header**: the value of the `lms_csrf` cookie, repeated
  in `X-CSRF-Token` (see Part 3 of the report for why);
- it turns error answers into an `ApiError` carrying the **French message**
  from the server, the stable `code`, and the per-field errors of a 422.

Forms show those messages as they are (`src/lib/formErrors.ts`): the backend
is the single source of validation rules, so the frontend never duplicates
them, and they are always in French. The only rule checked in the browser is
"both passwords are identical", which the server never sees.

## 8. Styles: CSS Modules

Each component has a `Something.module.css` file:

```tsx
import styles from "./Button.module.css";
<button className={styles.primary}>…</button>
```

Vite renames `.primary` to something unique like `_primary_x7f2a`, so two
components can both have a `.title` class without clashing. Shared colours
and spacing are CSS variables in `src/styles/global.css` (`var(--color-primary)`).

## 9. Accessibility, built in

- Every input has a real `<label>`; hints and errors are linked to it with
  `aria-describedby`, so screen readers read them (`src/components/ui/Field.tsx`).
- After a failed submit, focus moves to the error message (`FormError.tsx`).
- "Aller au contenu" is the first thing the Tab key reaches.
- After each navigation, focus moves to the main area, as a page load would.

## 10. The learner pages (step 6)

- **The address is the state** of the catalogue (`src/pages/CataloguePage.tsx`):
  `useSearchParams()` reads `?q=…&niveau=…` and writes it back, so a search
  can be bookmarked and the Back button works.
- **All cache keys live in one file**, `src/learning/queries.ts`, with the
  rules "after enrolling, refresh the course, the catalogue and my courses".
- **Optimistic update**: "Marquer comme terminée" changes the page at once,
  then confirms with the server, and puts the tick back if the request fails.
- **Markdown** (`src/components/learning/Markdown.tsx`) is turned into React
  elements, never into raw HTML: a `<script>` in a lesson is shown as text.
- **Videos and PDFs** are read straight from MinIO with a signed address
  (`src/components/learning/MediaViewers.tsx`). If the address expires during
  a long pause, the player asks for a new one and resumes at the same second.

## 11. Tracking what is watched (step 7)

- `src/learning/watchTracker.ts` is a plain TypeScript class (no React):
  fed with the video's `currentTime`, it builds *segments* of continuous
  playback and sends them every 15 s, on pause, seek, end, and when you
  leave the page (`fetch` with `keepalive`, so the request survives the page).
- The player resumes where you stopped and the lesson completes itself
  once 90 % of the video has been watched.
- Buttons that switch something on and off (favourite star, "utile ?") use
  `aria-pressed`, so screen readers announce them as toggles.
- In the browser's Network tab, filter on `watch` to see the reports and
  the server's answer (seconds watched, percentage, completion).

## 12. The studio and administration (step 8)

- **One hook for every change** (`src/studio/queries.ts`,
  `useStudioAction`): each studio endpoint answers with the whole course,
  which is put in the cache, so the editor always redraws from what the
  server saved.
- **Uploads with a progress bar** use `XMLHttpRequest`, because `fetch`
  cannot report upload progress. The browser posts the file straight to
  MinIO with a form signed by the API, then asks the API to verify it.
  MinIO accepts these cross-origin posts by default.
- **Code splitting**: the studio and administration pages are loaded with
  `React.lazy` only when someone opens them (`src/pages/restrictedPages.tsx`).
  In the Network tab you will see files such as `CourseEditorPage-….js`
  arrive the first time you open the studio.
- **`key` to reset a component**: the lesson editor is rendered with
  `key={lesson.id}`, so opening another lesson starts a fresh form instead
  of carrying the previous lesson's text.
- **Charts** are plain SVG drawn by React (`src/components/studio/Charts.tsx`),
  each with a title and a caption that states the conclusion in words.

## 13. Recommendations and the lab (step 9)

- **Keeping a list fresh**: the recommendations depend on your interests,
  enrolments and favourites. The hooks that change those call
  `invalidateQueries({ queryKey: ["recommendations"] })`, so the home page
  asks the server again the next time it is shown (`src/recommendations/queries.ts`).
- **Clicks that survive navigation**: opening a recommended course sends
  `POST /api/recommendations/clicks` with `keepalive`, like the video reports
  of step 7, because the click also leaves the page.
- **A form drawn from data**: the lab's parameter fields are generated from
  each algorithm's declaration sent by the API (label, help, bounds, choices),
  so adding a parameter in Python adds the field in the browser.
- **Controlled number fields**: a field whose value is a number cannot show
  an empty or half-typed value ("0,"). `NumberInput`
  (`src/components/lab/ParameterFields.tsx`) keeps the typed text in its own
  state and tells the parent only about valid numbers.

## 14. Everyday commands

```sh
make web-install   # once, and after package.json changes (npm ci)
make api           # terminal 1: FastAPI on :8000
make web           # terminal 2: React on http://localhost:5173
make web-test      # tests (Vitest + Testing Library, in a simulated browser)
make web-lint      # TypeScript + ESLint + Prettier
```

Open http://localhost:5173 in your Windows browser. Press F12 for the
developer tools: the **Network** tab shows every `/api` request and its
answer, the **Application** tab shows the cookies (`lms_session` is marked
HttpOnly: JavaScript cannot read it, by design).
