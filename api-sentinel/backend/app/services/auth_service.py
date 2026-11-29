from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, ConflictError, DomainValidationError
from app.core.passwords import hash_password, verify_password
from app.core.tokens import create_access_token
from app.models import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import TokenResponse
from app.schemas.user import UserRead, UserUpdate
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

INVALID_CREDENTIALS = "Invalid email or password"


class AuthService:
    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.users = UserRepository(db)

    def register(self, email: str, password: str, full_name: str | None) -> User:
        if self.users.get_by_email(email) is not None:
            raise ConflictError("An account with this email already exists")
        user = self.users.add(
            User(email=email.lower(), hashed_password=hash_password(password), full_name=full_name)
        )
        self.db.commit()
        logger.info("User registered id=%s", user.id)
        return user

    def authenticate(self, email: str, password: str) -> User:
        user = self.users.get_by_email(email)
        # Always run a password verification so timing does not reveal account existence.
        valid = verify_password(password, user.hashed_password if user else None)
        if user is None or not valid or not user.is_active:
            logger.info("Failed login attempt")
            raise AuthenticationError(INVALID_CREDENTIALS)
        user.last_login_at = utcnow()
        self.db.commit()
        return user

    def issue_token(self, user: User) -> TokenResponse:
        return TokenResponse(
            access_token=create_access_token(user.id),
            expires_in=self.settings.access_token_expire_minutes * 60,
            user=UserRead.model_validate(user),
        )

    def update_profile(self, user: User, data: UserUpdate) -> User:
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(user, field, value)
        self.db.commit()
        return user

    def change_password(self, user: User, current_password: str, new_password: str) -> None:
        if not verify_password(current_password, user.hashed_password):
            raise DomainValidationError.for_field("current_password", "Current password is incorrect")
        user.hashed_password = hash_password(new_password)
        self.db.commit()
        logger.info("Password changed user_id=%s", user.id)
