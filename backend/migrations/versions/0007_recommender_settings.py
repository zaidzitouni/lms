"""recommender settings and recommendation events

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-23 18:35:52.181440
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Autogenerate does not compare CHECK constraints: the two new event types
# are added by hand. Their names are longer than the old 20 characters.
EVENT_TYPES_BEFORE = (
    "lesson_viewed",
    "document_opened",
    "video_watched",
    "lesson_completed",
    "lesson_uncompleted",
    "course_enrolled",
    "course_left",
    "course_favorited",
    "course_unfavorited",
    "lesson_feedback",
    "catalogue_searched",
    "quiz_submitted",
)
EVENT_TYPES_AFTER = (*EVENT_TYPES_BEFORE, "recommendations_shown", "recommendation_clicked")


def _replace_event_check(values: tuple[str, ...]) -> None:
    # op.f(): the name is final; the naming convention must not prefix it again.
    name = op.f("ck_learning_events_event_type")
    op.drop_constraint(name, "learning_events", type_="check")
    listed = ", ".join(f"'{value}'" for value in values)
    op.create_check_constraint(name, "learning_events", f"type IN ({listed})")


def upgrade() -> None:
    op.create_table(
        "recommender_settings",
        sa.Column("id", sa.SmallInteger(), nullable=False),
        sa.Column("algorithm", sa.String(length=50), nullable=False),
        sa.Column(
            "parameters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("id = 1", name=op.f("ck_recommender_settings_single_row")),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_recommender_settings_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recommender_settings")),
    )
    op.alter_column(
        "learning_events",
        "type",
        existing_type=sa.VARCHAR(length=20),
        type_=sa.VARCHAR(length=40),
        existing_nullable=False,
    )
    _replace_event_check(EVENT_TYPES_AFTER)


def downgrade() -> None:
    op.execute(
        "DELETE FROM learning_events "
        "WHERE type IN ('recommendations_shown', 'recommendation_clicked')"
    )
    _replace_event_check(EVENT_TYPES_BEFORE)
    op.alter_column(
        "learning_events",
        "type",
        existing_type=sa.VARCHAR(length=40),
        type_=sa.VARCHAR(length=20),
        existing_nullable=False,
    )
    op.drop_table("recommender_settings")
