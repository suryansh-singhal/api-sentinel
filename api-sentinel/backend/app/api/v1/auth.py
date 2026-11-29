from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import DbSession
from app.core.rate_limit import ip_rate_limit
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.common import ErrorResponse
from app.schemas.user import UserRead
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])

_login_limit = ip_rate_limit("login", lambda s: s.rate_limit_login_per_minute)
_register_limit = ip_rate_limit("register", lambda s: s.rate_limit_register_per_minute)


@router.post(
    "/register",
    response_model=UserRead,
    status_code=201,
    dependencies=[Depends(_register_limit)],
    responses={409: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
    summary="Create an account",
)
def register(body: RegisterRequest, db: DbSession) -> UserRead:
    user = AuthService(db).register(body.email, body.password, body.full_name)
    return UserRead.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(_login_limit)],
    responses={401: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
    summary="Log in with email and password (JSON)",
)
def login(body: LoginRequest, db: DbSession) -> TokenResponse:
    service = AuthService(db)
    return service.issue_token(service.authenticate(body.email, body.password))


@router.post(
    "/token",
    response_model=TokenResponse,
    dependencies=[Depends(_login_limit)],
    summary="OAuth2 password flow (used by the Swagger 'Authorize' button)",
)
def token(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession) -> TokenResponse:
    service = AuthService(db)
    return service.issue_token(service.authenticate(form.username.strip().lower(), form.password))
