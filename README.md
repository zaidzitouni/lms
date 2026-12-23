# LMS with recommender systems

A French-language Learning Management System built with **FastAPI**,
**React** and **MinIO**, with a family of interchangeable recommender
systems (content-based, collaborative, rule-based and hybrid) and an
offline evaluation framework.

> The user interface is entirely in French. Code, API, database and
> technical documentation are in English.

## Repository layout

```
.
├── backend/        FastAPI application (uv project)                 [step 1]
├── recsys/         recommender-system library (uv package)          [step 9]
├── frontend/       React + TypeScript + Vite application            [step 5]
├── scripts/        developer utilities (environment check, storage check)
├── docs/           developer guides
├── report/         LaTeX technical report (one standalone file per part)
├── compose.yaml    local infrastructure: PostgreSQL, MinIO, Mailpit
└── Makefile        short aliases for common commands
```

## Quick start

Prerequisites: Windows 11 with WSL 2 (Ubuntu), Docker Desktop with WSL
integration, `uv`, Node.js 22+. See **[docs/setup-wsl.md](docs/setup-wsl.md)**.

```sh
cp .env.example .env     # edit the secrets
make doctor              # verify the environment
make up                  # start PostgreSQL, MinIO, Mailpit
make storage-check       # guided end-to-end MinIO test (backend's key)
make install             # Python dependencies (uv sync)
make migrate             # create/upgrade the database schema
make admin               # create the first administrator (ADMIN_EMAIL)
make seed                # optional: French demonstration catalogue
make api                 # API on http://localhost:8000/api/docs
make web-install         # frontend dependencies (npm ci), once
make web                 # in a second terminal: http://localhost:5173
```

New to React? Read **[docs/react-primer.md](docs/react-primer.md)**.

Who sees what: learners use the catalogue and *Mes cours*; instructors also
get **Studio** (`/studio`) to write courses, upload videos and PDFs, build
quizzes and read their course statistics; administrators also get
**Administration** (`/admin`) for the platform dashboard, accounts and
course ownership. To try the studio, promote an account in
*Administration → Gérer les utilisateurs*.

Recommendations: learners see *Recommandé pour vous* on their home page and
*Cours similaires* on each course page. Administrators study the 13
algorithms in **Administration → Algorithmes de recommandation**: read how
each works and its source code, run it on a made-up learner, and choose the
one learners get. `make seed` loads 14 published demo courses.

The three sentence-embedding algorithms need an optional install (PyTorch
CPU + Sentence Transformers, about 200 MB, then a 470 MB model downloaded
on first preparation):

```sh
make install-semantic    # then restart the API (make api)
```

and then *Préparer le modèle* in the lab. Without it they fall back to
popularity and say why.

Upgrading an existing checkout from step 3 or earlier? Run
`uv run scripts/upgrade_env_step4.py` once: it moves MinIO's root
credentials to `MINIO_ROOT_*` and creates the backend's own key.

| Service        | URL                     |
|----------------|-------------------------|
| MinIO console  | http://localhost:9001   |
| Mailpit inbox  | http://localhost:8025   |
| Application    | http://localhost:5173   |
| API docs       | http://localhost:8000/api/docs |
| PostgreSQL     | `localhost:5432`        |

## Roadmap

| Step | Content | Status |
|---|---|---|
| 0 | Environment, infrastructure, MinIO basics | done |
| 1 | Backend foundations | done |
| 2 | Accounts and security | done |
| 3 | Learning domain (courses, modules, lessons, enrolment) | done |
| 4 | MinIO integration (presigned upload/download) | done |
| 5 | React foundations | done |
| 6 | Learner interface (catalogue, courses, lesson reader, progress) | done |
| 7 | Tracking and analytics (instrumented player, resume, favourites, feedback) | done |
| 8 | Studio and administration (authoring, quizzes, accounts, dashboards) | done |
| 9 | Recommender systems I (baselines, content-based) | done |
| 10 | Recommender systems II (collaborative, rules, hybrids) | |
| 11 | Offline evaluation | |
| 12 | Hardening, deployment, final report | |
