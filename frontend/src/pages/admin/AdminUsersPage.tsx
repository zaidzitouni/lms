import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import type { AdminUser, UserRole } from "@/api/types";
import { useCurrentUser } from "@/auth/session";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { SelectField, TextField } from "@/components/ui/Field";
import { Loading } from "@/components/ui/Loading";
import { formatDate, ROLE_LABELS } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";
import { useUpdateUser, useUsers } from "@/studio/queries";

import styles from "../studio/Studio.module.css";

const PAGE_SIZE = 20;
const ROLE_OPTIONS = (Object.keys(ROLE_LABELS) as UserRole[]).map((role) => ({
  value: role,
  label: ROLE_LABELS[role],
}));

/**
 * Accounts: search, filter, change a role, deactivate. The filters live in
 * the address (?q=…&role=…&page=…) so a filtered list can be bookmarked and
 * "back" returns to it.
 */
export function AdminUsersPage() {
  usePageTitle("Utilisateurs");
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const role = (params.get("role") ?? "") as UserRole | "";
  const page = Math.max(1, Number(params.get("page") ?? "1") || 1);
  const [search, setSearch] = useState(q);
  const users = useUsers({
    q: q || undefined,
    role: role || undefined,
    offset: (page - 1) * PAGE_SIZE,
    limit: PAGE_SIZE,
  });

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next);
  };
  const pages = users.data ? Math.max(1, Math.ceil(users.data.total / PAGE_SIZE)) : 1;

  return (
    <>
      <div className={styles.header}>
        <div>
          <p className={styles.breadcrumb}>
            <Link to="/admin">Administration</Link>
          </p>
          <h1>Utilisateurs</h1>
        </div>
      </div>

      <form
        className={styles.inlineForm}
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          update({ q: search.trim(), page: "" });
        }}
      >
        <TextField
          label="Nom ou e-mail"
          type="search"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
          }}
        />
        <SelectField
          label="Rôle"
          value={role}
          options={[{ value: "", label: "Tous" }, ...ROLE_OPTIONS]}
          onChange={(event) => {
            update({ role: event.target.value, page: "" });
          }}
        />
        <Button type="submit" variant="secondary">
          Rechercher
        </Button>
      </form>

      {users.isPending ? (
        <Loading />
      ) : users.isError ? (
        <Alert tone="error">
          <p>{users.error.message}</p>
        </Alert>
      ) : users.data.items.length === 0 ? (
        <p>Aucun compte ne correspond.</p>
      ) : (
        <>
          <p className={styles.muted} role="status">
            {users.data.total} compte{users.data.total > 1 ? "s" : ""}
          </p>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">Nom</th>
                  <th scope="col">E-mail</th>
                  <th scope="col">Rôle</th>
                  <th scope="col">Dernière connexion</th>
                  <th scope="col">Compte</th>
                </tr>
              </thead>
              <tbody>
                {users.data.items.map((user) => (
                  <UserRow key={user.id} user={user} />
                ))}
              </tbody>
            </table>
          </div>
          {pages > 1 && (
            <nav className={styles.actions} aria-label="Pages">
              <Button
                variant="secondary"
                disabled={page <= 1}
                onClick={() => {
                  update({ page: String(page - 1) });
                }}
              >
                Précédente
              </Button>
              <span>
                Page {page} sur {pages}
              </span>
              <Button
                variant="secondary"
                disabled={page >= pages}
                onClick={() => {
                  update({ page: String(page + 1) });
                }}
              >
                Suivante
              </Button>
            </nav>
          )}
        </>
      )}
    </>
  );
}

function UserRow({ user }: { user: AdminUser }) {
  const update = useUpdateUser();
  const { user: me } = useCurrentUser();
  const isMe = me?.id === user.id;

  return (
    <tr>
      <td>
        {user.display_name}
        {isMe && <span className={styles.muted}> (vous)</span>}
      </td>
      <td>{user.email}</td>
      <td>
        <label className="visually-hidden" htmlFor={`role-${user.id}`}>
          Rôle de {user.display_name}
        </label>
        <select
          id={`role-${user.id}`}
          value={user.role}
          disabled={isMe || update.isPending}
          onChange={(event) => {
            update.mutate({ id: user.id, role: event.target.value as UserRole });
          }}
        >
          {ROLE_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        {update.isError && <p className={styles.warning}>{update.error.message}</p>}
      </td>
      <td>{user.last_login_at ? formatDate(user.last_login_at) : "Jamais"}</td>
      <td>
        <span className={`${styles.badge} ${user.is_active ? styles.published : styles.archived}`}>
          {user.is_active ? "Actif" : "Désactivé"}
        </span>{" "}
        {!isMe && (
          <button
            type="button"
            className={styles.iconButton}
            disabled={update.isPending}
            onClick={() => {
              update.mutate({ id: user.id, is_active: !user.is_active });
            }}
          >
            {user.is_active ? "Désactiver" : "Réactiver"}
            <span className="visually-hidden"> {user.display_name}</span>
          </button>
        )}
      </td>
    </tr>
  );
}
