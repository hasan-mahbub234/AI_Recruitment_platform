"""FastAPI dependencies that answer "who is calling?" for protected endpoints."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from app.core.dependencies import DbSession
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

# Reads "Authorization: Bearer <token>". tokenUrl tells Swagger where to log in.
# auto_error=False: we raise our own UnauthorizedError so the error shape stays consistent.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


async def get_current_user(
    db: DbSession, token: Annotated[str | None, Depends(oauth2_scheme)]
) -> User:
    if not token:
        raise UnauthorizedError("Not authenticated.", code="not_authenticated")
    claims = decode_access_token(token)
    user = await UserRepository(db).get_by_id(claims.user_id)
    # Checked on every request: a deactivated or deleted user is locked out
    # immediately, even though their access token hasn't expired yet.
    if user is None or not user.is_active:
        raise UnauthorizedError("Invalid access token.", code="invalid_token")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_superuser(user: CurrentUser) -> User:
    if not user.is_superuser:
        raise ForbiddenError("Platform administrator access required.")
    return user


CurrentSuperuser = Annotated[User, Depends(get_current_superuser)]
