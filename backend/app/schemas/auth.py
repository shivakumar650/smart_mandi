from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FarmerRegister(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    mobile: str = Field(pattern=r"^\+?[0-9]{8,15}$")
    password: str = Field(min_length=8, max_length=128)
    village: str = Field(min_length=1, max_length=120)
    district: str = Field(min_length=1, max_length=120)

    @field_validator("name", "village", "district")
    @classmethod
    def clean_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank")
        return cleaned

    @field_validator("mobile")
    @classmethod
    def clean_mobile(cls, value: str) -> str:
        return value.strip()


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    mobile: str | None
    email: str | None
    role: Literal["farmer", "admin"]
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserResponse

