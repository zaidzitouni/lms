import { Link } from "react-router";

import { useCurrentUser } from "@/auth/session";
import { RecommendedForYou } from "@/components/learning/Recommendations";
import { APP_NAME } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";

import styles from "./Page.module.css";

export function HomePage() {
  usePageTitle(null);
  const { user } = useCurrentUser();

  return (
    <>
      <section className={styles.hero}>
        <h1>{user ? `Bonjour, ${user.display_name}` : `Bienvenue sur ${APP_NAME}`}</h1>
        <p className={styles.lead}>
          Des cours en vidéo, en document et en texte, à suivre à votre rythme, avec des
          recommandations adaptées à votre profil.
        </p>
        <p className={styles.heroActions}>
          <Link to="/cours" className={styles.heroButton}>
            Parcourir le catalogue
          </Link>
          {user ? (
            <Link to="/mes-cours">Reprendre mes cours</Link>
          ) : (
            <Link to="/inscription">Créer un compte gratuit</Link>
          )}
        </p>
      </section>

      {user ? (
        <RecommendedForYou />
      ) : (
        <ul className={styles.features}>
          <li>
            <h2>Un catalogue en français</h2>
            <p>Recherchez par thème, niveau ou mot-clé, même sans accents.</p>
          </li>
          <li>
            <h2>Votre progression</h2>
            <p>Reprenez là où vous vous êtes arrêté, leçon par leçon.</p>
          </li>
          <li>
            <h2>Des suggestions pour vous</h2>
            <p>Le système de recommandation apprend de votre parcours.</p>
          </li>
        </ul>
      )}
    </>
  );
}
