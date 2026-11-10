"""HTTP layer for authentication: parse requests, call AuthService, shape responses."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.security import OAuth2PasswordRequestForm

from app.core.dependencies import DbSession
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.schemas import RefreshRequest, TokenPair
from app.modules.auth.service import AuthService
from app.modules.users.schemas import UserCreate, UserResponse

router = APIRouter(prefix="/auth", tags=["Auth"])


def get_auth_service(db: DbSession) -> AuthService:
    return AuthService(db)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def _client_info(request: Request) -> dict[str, str | None]:
    # Informational only (session list later). Behind a proxy, request.client is the
    # proxy's address; trusting X-Forwarded-For must be configured explicitly.
    return {
        "user_agent": request.headers.get("user-agent"),
        "ip": request.client.host if request.client else None,
    }


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, service: AuthServiceDep):
    return await service.register(data)


@router.post("/login", response_model=TokenPair)
async def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: AuthServiceDep,
):
    """OAuth2 password flow: form fields `username` (your email) and `password`."""
    return await service.login(form.username, form.password, **_client_info(request))


@router.post("/refresh", response_model=TokenPair)
async def refresh(request: Request, body: RefreshRequest, service: AuthServiceDep):
    return await service.refresh(body.refresh_token, **_client_info(request))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshRequest, service: AuthServiceDep) -> None:
    await service.logout(body.refresh_token)


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser):
    return user
