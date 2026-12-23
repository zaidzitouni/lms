import { useEffect, useRef } from "react";
import { Link, NavLink, Outlet, ScrollRestoration, useLocation, useNavigate } from "react-router";

import { useCurrentUser, useLogout } from "@/auth/session";
import { APP_NAME } from "@/lib/labels";

import styles from "./Layout.module.css";

/**
 * The frame around every page: header, main area, footer.
 * `<Outlet />` is where React Router renders the page matching the address.
 */
export function Layout() {
  const location = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  const previousPath = useRef(location.pathname);

  // A single-page app changes content without loading a new page, so the
  // browser does not reset focus. Move it to the main area after each
  // navigation, as a page load would, for keyboard and screen reader users.
  // Comparing with the previous address (rather than skipping the "first"
  // run) stays correct when React runs effects twice in development.
  useEffect(() => {
    if (previousPath.current === location.pathname) return;
    previousPath.current = location.pathname;
    // preventScroll: focusing must not scroll the header out of view;
    // <ScrollRestoration /> below puts the page at the top (or back where
    // it was, for "back" and "forward").
    mainRef.current?.focus({ preventScroll: true });
  }, [location.pathname]);

  return (
    <div className={styles.page}>
      <a className={styles.skipLink} href="#contenu">
        Aller au contenu
      </a>
      <Header />
      <main id="contenu" ref={mainRef} tabIndex={-1} className={styles.main}>
        <Outlet />
      </main>
      <ScrollRestoration />
      <footer className={styles.footer}>
        <p>
          {APP_NAME} · plateforme d’apprentissage · {new Date().getFullYear()}
        </p>
      </footer>
    </div>
  );
}

function Header() {
  const { user } = useCurrentUser();
  const logout = useLogout();
  const navigate = useNavigate();

  const navClass = ({ isActive }: { isActive: boolean }) =>
    isActive ? `${styles.navLink} ${styles.active}` : styles.navLink;

  return (
    <header className={styles.header}>
      <div className={styles.headerInner}>
        <Link to="/" className={styles.brand}>
          <span aria-hidden="true" className={styles.logo} />
          {APP_NAME}
        </Link>

        <nav aria-label="Navigation principale" className={styles.nav}>
          <NavLink to="/" end className={navClass}>
            Accueil
          </NavLink>
          <NavLink to="/cours" className={navClass}>
            Catalogue
          </NavLink>
          {user && (
            <NavLink to="/mes-cours" className={navClass}>
              Mes cours
            </NavLink>
          )}
          {(user?.role === "instructor" || user?.role === "admin") && (
            <NavLink to="/studio" className={navClass}>
              Studio
            </NavLink>
          )}
          {user?.role === "admin" && (
            <NavLink to="/admin" className={navClass}>
              Administration
            </NavLink>
          )}
        </nav>

        <div className={styles.account}>
          {user === undefined ? null : user ? (
            <>
              <NavLink to="/mon-compte" className={navClass}>
                <span className="visually-hidden">Mon compte : </span>
                {user.display_name}
              </NavLink>
              <button
                type="button"
                className={styles.linkButton}
                disabled={logout.isPending}
                onClick={() => {
                  logout.mutate(undefined, {
                    onSettled: () => void navigate("/", { replace: true }),
                  });
                }}
              >
                Se déconnecter
              </button>
            </>
          ) : (
            <>
              <NavLink to="/connexion" className={navClass}>
                Se connecter
              </NavLink>
              <Link to="/inscription" className={styles.cta}>
                Créer un compte
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
