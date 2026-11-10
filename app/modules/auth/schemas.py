"""API shapes for authentication.

Login has no schema here: POST /auth/login uses FastAPI's
`OAuth2PasswordRequestForm` (form fields `username` + `password`), the standard
OAuth2 "password" flow that Swagger's Authorize button understands.
Registration uses `UserCreate` from the users module.
"""

from typing import Literal

from pydantic import Field

from app.common.schemas import RequestModel, ResponseModel


class TokenPair(ResponseModel):
    """Returned by login and refresh.

    The refresh token appears here exactly once, when it is issued. The server keeps
    only its hash, so it can never be shown again: if the client loses it, the user
    logs in again.
    """

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds.")


class RefreshRequest(RequestModel):
    """Body for POST /auth/refresh and POST /auth/logout."""

    # token_urlsafe(48) produces 64 characters; the cap rejects absurd inputs
    # before we spend time hashing them.
    refresh_token: str = Field(min_length=1, max_length=512)
