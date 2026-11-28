#!/bin/sh
# Prepare MinIO for the LMS. Runs inside the `minio-setup` container on every
# `docker compose up`, and is safe to repeat: each command either creates
# something or confirms that it already exists.
#
# What it does, as MinIO's *root* user (the only time root is used):
#   1. wait until the MinIO server answers;
#   2. create the media bucket;
#   3. make sure the bucket is private (no anonymous access at all);
#   4. install the "lms-api" policy: read, write and delete objects in this
#      one bucket, nothing else (no other buckets, no administration);
#   5. create the backend's own user (S3_ACCESS_KEY / S3_SECRET_KEY) and
#      attach the policy to it.
# The backend then runs with that restricted user. If its key leaked, the
# damage would stay inside the media bucket.
set -eu

: "${MINIO_ROOT_USER:?missing MINIO_ROOT_USER}"
: "${MINIO_ROOT_PASSWORD:?missing MINIO_ROOT_PASSWORD}"
: "${S3_ACCESS_KEY:?missing S3_ACCESS_KEY}"
: "${S3_SECRET_KEY:?missing S3_SECRET_KEY}"
: "${S3_BUCKET:?missing S3_BUCKET}"

if [ "$S3_ACCESS_KEY" = "$MINIO_ROOT_USER" ]; then
  echo "S3_ACCESS_KEY must differ from MINIO_ROOT_USER: the backend needs its own key." >&2
  exit 1
fi

# The image runs as a non-root user: keep mc's configuration in /tmp.
export MC_CONFIG_DIR=/tmp/mc

echo "[1/5] Waiting for MinIO..."
attempt=0
until mc alias set local http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null 2>&1; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 60 ]; then
    echo "MinIO did not answer within 60 seconds (check: docker compose logs minio)." >&2
    exit 1
  fi
  sleep 1
done

echo "[2/5] Bucket '$S3_BUCKET'"
mc mb --ignore-existing "local/$S3_BUCKET"

echo "[3/5] Private bucket (anonymous access: none)"
mc anonymous set none "local/$S3_BUCKET"

echo "[4/5] Policy 'lms-api'"
sed "s/__BUCKET__/$S3_BUCKET/g" /setup/lms-api-policy.json > /tmp/lms-api-policy.json
mc admin policy create local lms-api /tmp/lms-api-policy.json

echo "[5/5] User '$S3_ACCESS_KEY'"
# Creating an existing user simply sets its secret again.
mc admin user add local "$S3_ACCESS_KEY" "$S3_SECRET_KEY"
if ! mc admin policy attach local lms-api --user "$S3_ACCESS_KEY" >/tmp/attach.log 2>&1; then
  # Attaching twice is reported as an error; that case is fine.
  if ! grep -qi "already" /tmp/attach.log; then
    cat /tmp/attach.log >&2
    exit 1
  fi
fi

echo "MinIO is ready for the LMS."
