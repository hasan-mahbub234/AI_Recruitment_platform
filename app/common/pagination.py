"""Limit/offset pagination shared by every list endpoint.

The upper bound on `limit` matters: without it a single request could ask for
every row in a table.
"""

from typing import Annotated

from fastapi import Depends, Query
from pydantic import BaseModel

MAX_PAGE_SIZE = 100


class PageParams(BaseModel):
    limit: int = 20
    offset: int = 0


def get_page_params(
    limit: int = Query(20, ge=1, le=MAX_PAGE_SIZE, description="Items per page"),
    offset: int = Query(0, ge=0, description="Number of items to skip"),
) -> PageParams:
    return PageParams(limit=limit, offset=offset)


PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
