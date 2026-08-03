"""Auth şemaları (backend.md Bölüm 3)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    firstName: str = Field(min_length=1, max_length=80)
    lastName: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class RefreshRequest(BaseModel):
    refreshToken: str = Field(max_length=2048)


class LogoutRequest(BaseModel):
    refreshToken: str = Field(max_length=2048)


class DeleteAccountRequest(BaseModel):
    confirmation: str = Field(min_length=1, max_length=32)


class ChangePasswordRequest(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=128)
    newPassword: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    firstName: str
    lastName: str
    email: str


class AuthResponse(BaseModel):
    user: UserOut
    accessToken: str
    refreshToken: str


class TokenPair(BaseModel):
    accessToken: str
    refreshToken: str
