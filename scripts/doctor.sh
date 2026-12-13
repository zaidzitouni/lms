#!/usr/bin/env bash
# Checks that the WSL development environment has everything the LMS needs.
# Usage:  bash scripts/doctor.sh
set -u

ok=0
fail=0

pass() { printf '  \033[32m[ok]\033[0m   %s\n' "$1"; ok=$((ok + 1)); }
warn() { printf '  \033[33m[warn]\033[0m %s\n' "$1"; }
bad()  { printf '  \033[31m[fail]\033[0m %s\n' "$1"; fail=$((fail + 1)); }

echo "LMS environment check"
echo

# 1. The repository must live in the Linux file system, not under /mnt/c.
case "$PWD" in
  /mnt/*) bad "Repository is under $PWD (Windows drive). Move it to ~/ for 5-10x faster file access." ;;
  *)      pass "Repository is in the Linux file system ($PWD)" ;;
esac

# 2. Command-line tools.
if command -v git >/dev/null; then pass "git $(git --version | awk '{print $3}')"; else bad "git missing: sudo apt install git"; fi

if command -v uv >/dev/null; then
  pass "uv $(uv --version | awk '{print $2}')"
else
  bad "uv missing: curl -LsSf https://astral.sh/uv/install.sh | sh"
fi

if command -v node >/dev/null; then
  # React Router 8 needs Node 22.22 or later.
  major=$(node --version | sed 's/^v//' | cut -d. -f1)
  minor=$(node --version | sed 's/^v//' | cut -d. -f2)
  if [ "$major" -gt 22 ] || { [ "$major" -eq 22 ] && [ "$minor" -ge 22 ]; }; then
    pass "node $(node --version)"
  else
    bad "node $(node --version) is too old (need 22.22+): nvm install --lts && nvm alias default node"
  fi
else
  bad "node missing: install nvm, then run: nvm install --lts"
fi

if command -v npm >/dev/null; then pass "npm $(npm --version)"; else bad "npm missing (it ships with node)"; fi

if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
  pass "docker compose $(docker compose version --short)"
  if docker info >/dev/null 2>&1; then
    pass "Docker daemon reachable"
  else
    bad "Docker daemon unreachable: start Docker Desktop and enable WSL integration for this distro"
  fi
else
  bad "docker missing: install Docker Desktop and enable Settings > Resources > WSL integration"
fi

# 3. Project configuration.
if [ -f .env ]; then
  pass ".env present"
  if grep -q 'change-me' .env; then warn ".env still contains 'change-me' placeholders"; fi
  if ! grep -q '^MINIO_ROOT_USER=' .env; then
    bad ".env predates step 4: run uv run scripts/upgrade_env_step4.py"
  fi
else
  bad ".env missing: cp .env.example .env"
fi

echo
echo "Summary: $ok ok, $fail failed"
[ "$fail" -eq 0 ]
