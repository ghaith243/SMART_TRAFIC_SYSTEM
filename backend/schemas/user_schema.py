from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

PASSWORD_MIN_LENGTH = 8
# Generous upper bound (PBKDF2 cost does not grow with the password length): never lock out an
# existing account because of a long passphrase, but refuse multi-megabyte payloads.
PASSWORD_MAX_LENGTH = 1024


def _normalize_email(value):
    # One account per mailbox: "Alice@Example.com" and "alice@example.com" are the same user.
    return str(value).strip().lower() if value is not None else value


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr = Field(..., max_length=254)
    password: str = Field(..., min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return _normalize_email(value)

    @field_validator("username")
    @classmethod
    def strip_username(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("username must have at least 3 characters")
        return value


class UserLogin(BaseModel):
    username: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = Field(default=None, max_length=254)
    password: str = Field(..., max_length=PASSWORD_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return _normalize_email(value)

    @field_validator("username")
    @classmethod
    def strip_username(cls, value):
        return value.strip() if value else value

    @model_validator(mode="after")
    def require_identifier(self):
        if not self.username and not self.email:
            raise ValueError("username or email is required")
        return self


class UserRead(BaseModel):
    id: int
    username: str
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TokenData(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class AuthResponse(BaseModel):
    user: UserRead
    destination: str
    token: TokenData
