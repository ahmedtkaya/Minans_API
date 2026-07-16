"""Auth şemaları (backend.md Bölüm 3)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    firstName: str = Field(min_length=1)
    lastName: str = Field(min_length=1)
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refreshToken: str


class LogoutRequest(BaseModel):
    refreshToken: str


class DeleteAccountRequest(BaseModel):
    confirmation: str = Field(min_length=1)


class ChangePasswordRequest(BaseModel):
    currentPassword: str = Field(min_length=1)
    newPassword: str = Field(min_length=1)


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
