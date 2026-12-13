import { isRouteErrorResponse, Link, useRouteError } from "react-router";

import { Alert } from "@/components/ui/Alert";
import { usePageTitle } from "@/lib/usePageTitle";

/** Any address that matches no route. */
export function NotFoundPage() {
  usePageTitle("Page introuvable");
  return (
    <>
      <h1>Page introuvable</h1>
      <p>L’adresse demandée ne correspond à aucune page.</p>
      <Link to="/">Revenir à l’accueil</Link>
    </>
  );
}

/**
 * Shown by React Router when rendering a page throws: a bug must not leave a
 * blank screen. The technical detail goes to the console for developers.
 */
export function RouteErrorPage() {
  const error = useRouteError();
  usePageTitle("Erreur");
  console.error(error);

  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />;
  return (
    <main style={{ maxWidth: "40rem", margin: "4rem auto", padding: "0 1rem" }}>
      <h1>Une erreur est survenue</h1>
      <Alert tone="error">
        <p>
          Cette page n’a pas pu s’afficher. Rechargez-la ; si le problème persiste, réessayez plus
          tard.
        </p>
      </Alert>
      <a href="/">Revenir à l’accueil</a>
    </main>
  );
}
