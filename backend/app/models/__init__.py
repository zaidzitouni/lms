"""ORM models.

Every model module must be imported here: Alembic imports this package to
discover the tables it should manage.
"""

from app.models.base import Base

__all__ = ["Base"]
