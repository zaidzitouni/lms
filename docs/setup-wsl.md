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
                              # (minio-volume-init shows "exited (0)": normal)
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

Open <http://localhost:9001> and log in with `S3_ACCESS_KEY` /
`S3_SECRET_KEY` from `.env`. After `make storage-check` you will see the
`lms-media` bucket. Note that the console in recent community builds is
mostly an object browser. Administration is done through the API.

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
| `docker: command not found` in WSL | Enable WSL integration for Ubuntu in Docker Desktop, then reopen the terminal |
| `port is already allocated` | Change the port in `.env` (e.g. `POSTGRES_PORT=5433`) and `make up` again |
| MinIO restarts in a loop | `docker compose logs minio`. A permission error on `/data` means `minio-volume-init` did not run: `docker compose up -d --force-recreate` |
| `Cannot reach MinIO` from the script | `make ps`; wait a few seconds after `make up` |
| Very slow `npm install` / `uv sync` | The project is under `/mnt/c`: move it to `~/projects` |
| Start from scratch | `make reset-data` deletes **all** local data volumes |
