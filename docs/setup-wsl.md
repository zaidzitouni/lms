# Development environment setup (Windows 11 + WSL 2 + Ubuntu)

This guide is done **once**. It installs every tool the project needs and
explains what each one is for. Commands are typed in the **Ubuntu (WSL)
terminal** unless stated otherwise.

## 0. The big picture

```
Windows 11
├── Browser (Edge/Chrome)  ── opens http://localhost:5173, :9001, :8025
├── Docker Desktop         ── runs containers on behalf of WSL
└── WSL 2 / Ubuntu
    ├── ~/projects/lms     ── the code (Linux file system = fast)
    ├── uv                 ── Python: versions, virtualenvs, dependencies
    ├── nvm → node + npm   ── JavaScript tooling for React
    └── docker CLI         ── talks to Docker Desktop
```

WSL 2 forwards `localhost`, so a server started in Ubuntu is reachable
from the Windows browser at the same address.

## 1. Keep the code in the Linux file system

Clone or create the project under your Linux home (`~/projects/lms`),
**not** under `/mnt/c/...`. Accessing Windows drives from WSL is many times
slower, and file watching (auto-reload) can break there.

```sh
mkdir -p ~/projects && cd ~/projects
# later: git clone <your-repo> lms   (or unzip the delivered skeleton here)
```

From Windows you can still open the folder in VS Code with
`code .` (install the **WSL** extension in VS Code first).

## 2. Base packages

```sh
sudo apt update && sudo apt upgrade -y
sudo apt install -y git make curl build-essential
```

## 3. uv (Python)

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
exec $SHELL          # reload the shell so `uv` is on the PATH
uv --version
uv python install 3.13
```

`uv` manages Python versions too, so there is no need for the system
Python or `pip`.

## 4. Node.js and npm (for React), new to you

**What they are.** React code is written in TypeScript/JSX, which browsers
cannot run directly. **Node.js** is a JavaScript runtime that runs the
development tools on your machine: the **Vite** dev server, the TypeScript
compiler and the test runner. **npm** is Node's package manager, the
equivalent of `uv add` for JavaScript. In production only the compiled
static files are needed, not Node.

**Why nvm.** `nvm` (Node Version Manager) installs Node in your home
directory and lets you switch versions, much as `uv python install` does
for Python. Avoid `apt install nodejs`: Ubuntu's version is usually outdated.

```sh
# Install nvm (check https://github.com/nvm-sh/nvm for the latest version tag)
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
exec $SHELL
nvm install --lts     # the current Long-Term-Support release
node --version        # must be 22 or newer
npm --version
```

Analogy table:

| Python world            | JavaScript world                 |
|-------------------------|----------------------------------|
| `uv`                    | `npm`                            |
| `pyproject.toml`        | `package.json`                   |
| `uv.lock`               | `package-lock.json`              |
| `.venv/`                | `node_modules/`                  |
| `uv sync`               | `npm ci` (or `npm install`)      |
| `uv run pytest`         | `npm test` / `npm run <script>`  |

## 5. Docker Desktop

Docker runs the supporting services (PostgreSQL, MinIO, Mailpit) in
isolated **containers**, so you do not install them on Ubuntu itself.

1. On **Windows**, install Docker Desktop from docker.com and start it.
2. Docker Desktop → *Settings* → *General*: tick **Use the WSL 2 based engine**.
3. *Settings* → *Resources* → *WSL integration*: enable your **Ubuntu** distro.
4. Back in the Ubuntu terminal:

```sh
docker version
docker compose version
docker run --rm hello-world
```

Vocabulary: an **image** is a packaged application (like a class); a
**container** is a running instance of it (like an object); a **volume**
is a named disk area that survives when the container is deleted. That is
where the database and the uploaded files live.

## 6. First start of the infrastructure

```sh
cd ~/projects/lms
cp .env.example .env          # then edit .env and replace every "change-me"
make doctor                   # checks all of the above
make up                       # = docker compose up -d
make ps                       # all services should be "running"
docker compose logs minio-setup   # should end with "MinIO is ready for the LMS."
                              # (minio-volume-init and minio-setup are one-shot
                              #  helpers: "exited (0)" in `docker compose ps -a`)
make storage-check            # guided MinIO test, see below
```

## 7. MinIO in ten minutes, new to you

**What it is.** MinIO is an *object storage* server. Unlike a file system,
it does not have real folders. It stores **objects** (a file's bytes plus
metadata such as its content type) inside **buckets** (top-level
containers), and each object is identified by a **key**, an arbitrary
string such as `courses/42/lessons/7/video.mp4`. The slashes are just
characters, but consoles display them as folders.

**Why not save files on disk?** Object storage separates files from the
application server. Several API servers can share it, it scales to
terabytes, and it can hand out **presigned URLs**: links that contain a
cryptographic signature and an expiry time. The browser streams a video
*directly* from MinIO using such a link, without the API relaying the
bytes and without the browser ever knowing a password.

**Why the S3 API.** MinIO implements Amazon S3's HTTP API. Our Python
code uses `boto3`, the official AWS SDK, simply pointed at
`http://localhost:9000`. Moving to AWS S3, Cloudflare R2, Garage or another
S3-compatible service later is a configuration change, not a code change.

**The two ports.**

| Port | What                 | Who uses it                      |
|------|----------------------|----------------------------------|
| 9000 | S3 API               | the backend (and presigned URLs) |
| 9001 | Web console          | you, in the Windows browser      |

Open <http://localhost:9001> and log in with `MINIO_ROOT_USER` /
`MINIO_ROOT_PASSWORD` from `.env`. You will see the `lms-media` bucket.
Note that the console in recent community builds is mostly an object
browser. Administration is done with the `mc` command (see below).

**Two accounts, on purpose.** MinIO has a *root* account that can do
anything, including deleting every bucket. The backend must not hold it.
On every `docker compose up`, a short-lived container called
`minio-setup` (script: `infra/minio/setup.sh`) logs in as root and:

1. creates the `lms-media` bucket;
2. makes it **private**: no object can be read without a signature;
3. installs a **policy** named `lms-api` (file
   `infra/minio/lms-api-policy.json`) allowing exactly: list this bucket,
   and read, write and delete objects *inside this bucket*;
4. creates the user `S3_ACCESS_KEY` (`lms-api`) and attaches the policy.

The backend then works with `S3_ACCESS_KEY` / `S3_SECRET_KEY`. If that
key leaked, it could not touch other buckets or change any setting.
`make storage-setup` re-runs the script by hand.

**How an upload works (step 4).** The file never goes through the API:

1. the browser asks the API: "I want to upload `cours.pdf`, 2 MB";
2. the API checks the request and answers with a **presigned upload
   form**: a signed policy that MinIO itself enforces (this exact key, this
   type, this exact size, valid 15 minutes);
3. the browser sends the file straight to MinIO with that form;
4. the browser tells the API it has finished; the API reads the first and
   last bytes of the stored object to check that it really is a PDF (or an
   MP4, whose duration it reads from the file), then attaches it to the
   lesson. A fake file is deleted and refused with a French message.

Learners then receive a **presigned download link** valid for two hours.
The `<video>` element streams from it, requesting byte ranges as you seek.

Try it before the React interface exists:

```sh
uv run scripts/upload_media.py --email you@example.com LESSON_ID video.mp4
```

(The lesson must be a `video` or `document` lesson of a course you own;
create one in the API docs under *studio*.)

**CORS.** The browser page lives on `http://localhost:5173` and the
upload goes to `http://localhost:9000`, a different *origin*. Browsers
only allow such cross-origin requests when the target says so. MinIO is
started with `MINIO_API_CORS_ALLOW_ORIGIN` set to `FRONTEND_URL`, so it
accepts requests from the React app and no other web site.

**About the image.** MinIO Inc. stopped publishing free Docker images in
October 2025 and archived the community repository in 2026. We use
Chainguard's free rebuild (`cgr.dev/chainguard/minio`) for **local
development only**. The application only speaks the S3 API, so nothing
in the code depends on MinIO specifically.

## 8. Mailpit

Mailpit pretends to be an SMTP server. Every e-mail the backend sends
(password reset, notifications) lands in its inbox at
<http://localhost:8025> instead of reaching real people.

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `/api/health/ready` answers 503 with `storage_unavailable` | `docker compose logs minio-setup`; then `make storage-setup` |
| `minio-setup` says "MinIO did not answer" | `docker compose logs minio`: usually wrong `MINIO_ROOT_*` values for an existing volume |
| `docker: command not found` in WSL | Enable WSL integration for Ubuntu in Docker Desktop, then reopen the terminal |
| `port is already allocated` | Change the port in `.env` (e.g. `POSTGRES_PORT=5433`) and `make up` again |
| MinIO restarts in a loop | `docker compose logs minio`. A permission error on `/data` means `minio-volume-init` did not run: `docker compose up -d --force-recreate` |
| `Cannot reach MinIO` from the script | `make ps`; wait a few seconds after `make up` |
| Very slow `npm install` / `uv sync` | The project is under `/mnt/c`: move it to `~/projects` |
| Start from scratch | `make reset-data` deletes **all** local data volumes |
