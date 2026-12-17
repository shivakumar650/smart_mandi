from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


VehicleType = Literal["Tractor", "Truck", "Mini Truck", "Other"]


class VehicleCreate(BaseModel):
    registration_number: str = Field(min_length=3, max_length=20, pattern=r"^[A-Za-z0-9][A-Za-z0-9 -]{1,18}[A-Za-z0-9]$")
    vehicle_type: VehicleType
    capacity: float = Field(gt=0, le=100000)

    @field_validator("registration_number")
    @classmethod
    def normalize_registration(cls, value: str) -> str:
        return value.strip().upper()


class VehicleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    registration_number: str
    vehicle_type: VehicleType
    capacity: float
    created_at: datetime


class WhatsAppPreferencesUpdate(BaseModel):
    enabled: bool


class SubmissionResponse(BaseModel):
    farmer_id: int | None = None
    id: int
    vehicle_id: int
    vehicle_registration_number: str
    crop_type: str
    quantity: float
    moisture_reading: float | None
    status: str
    created_at: datetime
    image_url: str | None = None
    predicted_quality: str | None = None
    quality_confidence: float | None = None
    quality_source: str | None = None
    quality_model_version: str | None = None
    predicted_duration: float | None = None
    duration_source: str | None = None
    duration_model_version: str | None = None
    token_id: int | None = None
    token_number: str | None = None
    queue_position: int | None = None
    queue_status: str | None = None
    estimated_waiting_time: float | None = None
    queue_work_ahead_minutes: float | None = None
    allocation_message: str | None = None
    scheduled_start: datetime | None = None
    assigned_bay: str | None = None


class FarmerDashboardResponse(BaseModel):
    farmer_id: int
    farmer_name: str
    village: str
    district: str
    vehicle_count: int
    submission_count: int
    recent_submissions: list[SubmissionResponse]


class SubmissionDetailResponse(SubmissionResponse):
    class_probabilities: dict[str, float] | None = None
    training_data_source: str | None = None
