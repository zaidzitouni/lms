"""Enable the PostgreSQL extensions the LMS relies on.

* ``citext``   case-insensitive text: e-mail uniqueness without lower() tricks;
* ``unaccent`` accent-insensitive search ("evaluation" finds "évaluation");
* ``pg_trgm``  trigram similarity: tolerant search and fast ILIKE indexes.

All three ship with the official PostgreSQL images. Creating an extension
requires a privileged role, which the development database user is.

Revision ID: 0001
Revises:
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXTENSIONS = ("citext", "unaccent", "pg_trgm")


def upgrade() -> None:
    for extension in EXTENSIONS:
        op.execute(f'CREATE EXTENSION IF NOT EXISTS "{extension}"')


def downgrade() -> None:
    for extension in reversed(EXTENSIONS):
        op.execute(f'DROP EXTENSION IF EXISTS "{extension}"')
