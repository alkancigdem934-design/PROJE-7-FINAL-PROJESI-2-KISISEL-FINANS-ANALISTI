"""Authentication and user profile schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import CurrencyCode, NonNegativeMinorAmount, StrictBaseModel


class RegisterRequest(StrictBaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="Kullanıcı", min_length=1, max_length=120)
    kvkk_accepted: bool = False

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        lowered = value.strip().lower()
        if "@" not in lowered or "." not in lowered.split("@", 1)[1]:
            raise ValueError("Geçerli bir e-posta adresi girin.")
        return lowered


class LoginRequest(StrictBaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class PasswordResetRequest(StrictBaseModel):
    email: str = Field(min_length=5, max_length=254)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        lowered = value.strip().lower()
        if "@" not in lowered or "." not in lowered.split("@", 1)[1]:
            raise ValueError("Geçerli bir e-posta adresi girin.")
        return lowered


class ProfileUpdateRequest(StrictBaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    preferred_currency: CurrencyCode | None = None
    locale: str | None = Field(default=None, min_length=2, max_length=16)
    monthly_income_target_minor: NonNegativeMinorAmount | None = None
    onboarding_completed: bool | None = None

    @field_validator("preferred_currency")
    @classmethod
    def _upper_currency(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None


class ProfileResponse(BaseModel):
    id: str
    email: str | None = None
    display_name: str
    preferred_currency: str
    locale: str
    monthly_income_target_minor: int | None = None
    onboarding_completed: bool
    created_at: str
    updated_at: str


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user: ProfileResponse
