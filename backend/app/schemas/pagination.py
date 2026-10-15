"""Page-based pagination used by every list endpoint that returns a table."""

from __future__ import annotations

from math import ceil
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_PAGE_SIZE = 100

SortOrder = Literal["asc", "desc"]


class PageQuery(BaseModel):
    """`?page=&page_size=` query parameters. Unknown parameters are rejected."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(1, ge=1, description="1-based page number.")
    page_size: int = Field(25, ge=1, le=MAX_PAGE_SIZE, description="Items per page.")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page[T](BaseModel):
    """One page of results plus what a table needs to render its pagination."""

    items: list[T]
    total: int = Field(ge=0, description="Matching items across all pages.")
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=MAX_PAGE_SIZE)
    total_pages: int = Field(ge=0)

    @classmethod
    def build(cls, items: list[T], total: int, query: PageQuery) -> Page[T]:
        return cls(
            items=items,
            total=total,
            page=query.page,
            page_size=query.page_size,
            total_pages=ceil(total / query.page_size),
        )
