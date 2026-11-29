from __future__ import annotations

from fastapi import APIRouter, Response

from app.api.deps import CurrentUser, DbSession
from app.schemas.user import PasswordChange, UserRead, UserUpdate
from app.services.auth_service import AuthService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserRead, summary="Current user profile")
def read_me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.patch("/me", response_model=UserRead, summary="Update profile and alert preferences")
def update_me(body: UserUpdate, user: CurrentUser, db: DbSession) -> UserRead:
    return UserRead.model_validate(AuthService(db).update_profile(user, body))


@router.post("/me/password", status_code=204, summary="Change password")
def change_password(body: PasswordChange, user: CurrentUser, db: DbSession) -> Response:
    AuthService(db).change_password(user, body.current_password, body.new_password)
    return Response(status_code=204)
