from datetime import date, datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, LargeBinary, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('farmer', 'admin')", name="ck_users_role"),
        CheckConstraint("mobile IS NOT NULL OR email IS NOT NULL", name="ck_users_contact_required"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    mobile: Mapped[str | None] = mapped_column(String(16), unique=True)
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="farmer", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    farmer: Mapped["Farmer | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class Farmer(Base):
    __tablename__ = "farmers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    village: Mapped[str] = mapped_column(String(120), nullable=False)
    district: Mapped[str] = mapped_column(String(120), nullable=False)
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    whatsapp_opted_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    whatsapp_opted_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="farmer")
    vehicles: Mapped[list["Vehicle"]] = relationship(back_populates="farmer", cascade="all, delete-orphan")
    submissions: Mapped[list["CropSubmission"]] = relationship(back_populates="farmer", cascade="all, delete-orphan")


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint("vehicle_type IN ('Tractor', 'Truck', 'Mini Truck', 'Other')", name="ck_vehicles_type"),
        CheckConstraint("capacity > 0", name="ck_vehicles_capacity_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    registration_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(20), nullable=False)
    capacity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    farmer: Mapped[Farmer] = relationship(back_populates="vehicles")
    submissions: Mapped[list["CropSubmission"]] = relationship(back_populates="vehicle")


class CropSubmission(Base):
    __tablename__ = "crop_submissions"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_crop_submissions_quantity_positive"),
        CheckConstraint("moisture_reading IS NULL OR (moisture_reading >= 0 AND moisture_reading <= 100)", name="ck_crop_submissions_moisture_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, index=True)
    crop_type: Mapped[str] = mapped_column(String(80), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    image_path: Mapped[str | None] = mapped_column(String(80))
    moisture_reading: Mapped[float | None] = mapped_column(Numeric(5, 2))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="analysis_pending", index=True)
    crop_check: Mapped[str] = mapped_column(String(16), nullable=False, default="unverified")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    farmer: Mapped[Farmer] = relationship(back_populates="submissions")
    vehicle: Mapped[Vehicle] = relationship(back_populates="submissions")
    bay_assignment: Mapped["UnloadingBay | None"] = relationship(back_populates="current_submission", foreign_keys="UnloadingBay.current_submission_id", uselist=False)
    quality_result: Mapped["CropQualityResult | None"] = relationship(back_populates="submission", cascade="all, delete-orphan", uselist=False)
    prediction_record: Mapped["PredictionRecord | None"] = relationship(back_populates="submission", cascade="all, delete-orphan", uselist=False)
    queue_token: Mapped["QueueToken | None"] = relationship(back_populates="submission", cascade="all, delete-orphan", uselist=False)
    image: Mapped["SubmissionImage | None"] = relationship(back_populates="submission", cascade="all, delete-orphan", uselist=False)


class SubmissionImage(Base):
    """Crop photos live in the database because serverless functions have no durable disk."""

    __tablename__ = "submission_images"

    submission_id: Mapped[int] = mapped_column(ForeignKey("crop_submissions.id", ondelete="CASCADE"), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    submission: Mapped[CropSubmission] = relationship(back_populates="image")


class CropQualityResult(Base):
    __tablename__ = "crop_quality_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("crop_submissions.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    predicted_quality: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Numeric(6, 5))
    class_probabilities: Mapped[dict | None] = mapped_column(JSON)
    model_version: Mapped[str] = mapped_column(String(120), nullable=False)
    inference_source: Mapped[str] = mapped_column(String(32), nullable=False)
    identified_crop: Mapped[str | None] = mapped_column(String(80))
    identified_confidence: Mapped[float | None] = mapped_column(Numeric(6, 5))
    crop_candidates: Mapped[list | None] = mapped_column(JSON)
    operator_grade: Mapped[str | None] = mapped_column(String(16))
    graded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    submission: Mapped[CropSubmission] = relationship(back_populates="quality_result")


class PredictionRecord(Base):
    __tablename__ = "prediction_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("crop_submissions.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    predicted_duration: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    actual_duration: Mapped[float | None] = mapped_column(Numeric(10, 2))
    feature_snapshot: Mapped[dict | None] = mapped_column(JSON)
    model_version: Mapped[str] = mapped_column(String(120), nullable=False)
    training_data_source: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    submission: Mapped[CropSubmission] = relationship(back_populates="prediction_record")


class QueueToken(Base):
    __tablename__ = "queue_tokens"
    __table_args__ = (
        CheckConstraint("status IN ('booked', 'waiting', 'called', 'unloading', 'completed', 'cancelled', 'no_show')", name="ck_queue_tokens_status"),
        CheckConstraint("predicted_duration > 0", name="ck_queue_tokens_duration_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("crop_submissions.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    queue_position: Mapped[int | None] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="waiting", index=True)
    predicted_duration: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    estimated_waiting_time: Mapped[float | None] = mapped_column(Numeric(10, 2))
    assigned_bay_id: Mapped[int | None] = mapped_column(ForeignKey("unloading_bays.id", ondelete="SET NULL"), index=True)
    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    public_code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False, index=True)
    booked_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    called_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    priority_score: Mapped[float | None] = mapped_column(Numeric(10, 2))
    priority_breakdown: Mapped[list | None] = mapped_column(JSON)
    boost_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    boost_reason: Mapped[str | None] = mapped_column(String(160))
    no_show_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)

    submission: Mapped[CropSubmission] = relationship(back_populates="queue_token")
    assigned_bay: Mapped["UnloadingBay | None"] = relationship(foreign_keys=[assigned_bay_id])
    unloading_record: Mapped["UnloadingRecord | None"] = relationship(back_populates="token", cascade="all, delete-orphan", uselist=False)
    events: Mapped[list["QueueEvent"]] = relationship(back_populates="token", cascade="all, delete-orphan", order_by="QueueEvent.id")


class UnloadingBay(Base):
    __tablename__ = "unloading_bays"
    __table_args__ = (
        CheckConstraint("status IN ('available', 'occupied', 'maintenance')", name="ck_unloading_bays_status"),
        CheckConstraint("max_capacity > 0", name="ck_unloading_bays_capacity_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bay_name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    supported_crop_types: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    max_capacity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="available", index=True)
    current_submission_id: Mapped[int | None] = mapped_column(ForeignKey("crop_submissions.id", ondelete="SET NULL"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    current_submission: Mapped["CropSubmission | None"] = relationship(back_populates="bay_assignment", foreign_keys=[current_submission_id])


class UnloadingRecord(Base):
    __tablename__ = "unloading_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_id: Mapped[int] = mapped_column(ForeignKey("queue_tokens.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    actual_start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_duration: Mapped[float | None] = mapped_column(Numeric(10, 2))
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    token: Mapped[QueueToken] = relationship(back_populates="unloading_record")


class QueueEvent(Base):
    """Append-only audit trail; every queue decision is recorded here and shown on the token timeline."""

    __tablename__ = "queue_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_id: Mapped[int] = mapped_column(ForeignKey("queue_tokens.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    detail: Mapped[dict | None] = mapped_column(JSON)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)

    token: Mapped[QueueToken] = relationship(back_populates="events")


class Notification(Base):
    """Stores a message kind and parameters, so the client can render it in the farmer's language."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    token_id: Mapped[int | None] = mapped_column(ForeignKey("queue_tokens.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    params: Mapped[dict | None] = mapped_column(JSON)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    whatsapp_status: Mapped[str] = mapped_column(String(16), nullable=False, default="skipped", server_default="skipped", index=True)
    whatsapp_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    whatsapp_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    whatsapp_next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    whatsapp_last_error: Mapped[str | None] = mapped_column(String(1000))
    whatsapp_message_id: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)


class DailyRate(Base):
    __tablename__ = "daily_rates"
    __table_args__ = (
        UniqueConstraint("rate_date", "crop_key", name="uq_daily_rates_date_crop"),
        CheckConstraint("min_price > 0 AND modal_price >= min_price AND max_price >= modal_price", name="ck_daily_rates_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rate_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    crop_key: Mapped[str] = mapped_column(String(80), nullable=False)
    min_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    modal_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    max_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class MandiSetting(Base):
    """Single-row configuration, plus the version counter that live clients watch for changes."""

    __tablename__ = "mandi_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    mandi_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Smart Mandi")
    queue_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_tick_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    weights: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    grace_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    slot_capacity_per_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    open_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    close_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    auto_dispatch: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    autopilot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
