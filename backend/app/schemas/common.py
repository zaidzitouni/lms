"""Schemas shared by several features."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, Field


class Page[T](BaseModel):
    """One page of a list endpoint.

    ``total`` is the number of matching rows across all pages, so a client
    can display "page 2 of 7" or decide whether to load more.
    """

    items: list[T]
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)


#: Reusable query parameters for paginated endpoints.
Offset = Annotated[int, Query(ge=0, description="Nombre d’éléments à ignorer.")]
Limit = Annotated[int, Query(ge=1, le=100, description="Nombre d’éléments par page.")]
