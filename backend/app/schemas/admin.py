from typing import Literal

from pydantic import BaseModel, Field, field_validator


class BayCreate(BaseModel):
    bay_name: str = Field(min_length=2, max_length=80)
    supported_crop_types: list[str] = Field(min_length=1, max_length=30)
    max_capacity: float = Field(gt=0, le=100000)

    @field_validator("bay_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Bay name cannot be blank")
        return cleaned

    @field_validator("supported_crop_types")
    @classmethod
    def clean_crop_types(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(item.strip() for item in values if item.strip()))
        if not cleaned:
            raise ValueError("Add at least one supported crop type")
        return cleaned


class BayStatusUpdate(BaseModel):
    status: Literal["available", "maintenance"]


class CallRequest(BaseModel):
    bay_id: int | None = None


class BoostRequest(BaseModel):
    minutes: int = Field(ge=0, le=240)
    reason: str = Field(default="", max_length=160)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        return value.strip()


class GradeRequest(BaseModel):
    grade: Literal["Good", "Medium", "Poor"]


class CropDecision(BaseModel):
    crop: str = Field(min_length=2, max_length=80)


class RateEntry(BaseModel):
    crop_key: str = Field(min_length=2, max_length=80)
    min_price: float = Field(gt=0, le=1000000)
    modal_price: float = Field(gt=0, le=1000000)
    max_price: float = Field(gt=0, le=1000000)


class SettingsUpdate(BaseModel):
    mandi_name: str = Field(min_length=2, max_length=120)
    grace_minutes: int = Field(ge=1, le=120)
    slot_capacity_per_hour: int = Field(ge=1, le=200)
    open_hour: int = Field(ge=0, le=23)
    close_hour: int = Field(ge=1, le=24)
    auto_dispatch: bool
    weights: dict[str, float]


class LabRequest(BaseModel):
    vehicles: int = Field(default=80, ge=5, le=400)
    hours: float = Field(default=8, ge=1, le=16)
    seed: int = Field(default=7, ge=0, le=1000000)
    weights: dict[str, float] | None = None


class RushRequest(BaseModel):
    count: int = Field(default=8, ge=1, le=30)
