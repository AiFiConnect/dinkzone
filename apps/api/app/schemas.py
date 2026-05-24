from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class HealthResponse(BaseModel):
    status: str
    app: str
    env: str


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    role: str


class CourtCreate(BaseModel):
    owner_id: UUID
    name: str
    location: str
    hourly_rate: float
    dz_credit_burn_per_booking: int = 15


class BookingCreate(BaseModel):
    player_id: UUID
    court_id: UUID
    owner_id: UUID
    payment_reference: str | None = None
    notes: str | None = None


class BookingRequestCreate(BaseModel):
    player_name: str = Field(min_length=2, max_length=255)
    player_email: EmailStr | None = None
    player_phone: str | None = Field(default=None, max_length=80)
    court_id: UUID | None = None
    requested_date: str | None = Field(default=None, max_length=40)
    requested_time: str | None = Field(default=None, max_length=40)
    party_size: int = Field(default=1, ge=1, le=40)
    open_play: bool = False
    notes: str | None = None


class OwnerSignupCreate(BaseModel):
    business_name: str = Field(min_length=2, max_length=255)
    contact_name: str = Field(min_length=2, max_length=255)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=80)
    city: str | None = Field(default=None, max_length=120)
    facility_address: str | None = Field(default=None, max_length=255)
    facility_notes: str | None = None


class CreditTopupRequest(BaseModel):
    owner_id: UUID | None = None
    amount: int
    bucket: Literal["operating", "promo"] = "operating"
    memo: str | None = None
    actor_label: str | None = None


class BookingStatusUpdate(BaseModel):
    status: Literal["pending", "confirmed", "cancelled", "completed"]
    admin_notes: str | None = None
    actor_label: str | None = None


class OwnerStatusUpdate(BaseModel):
    status: Literal["pending", "contacted", "approved", "rejected", "active"]
    actor_label: str | None = None


class PublicCourtItem(BaseModel):
    id: UUID
    owner_id: UUID
    name: str
    location: str
    hourly_rate: float
    dz_credit_burn_per_booking: int
    owner_business_name: str


class LedgerItem(BaseModel):
    id: UUID
    owner_id: UUID
    booking_id: UUID | None
    txn_type: str
    credit_bucket: str
    amount: int
    balance_after: int
    memo: str | None
    actor_label: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class OwnerSignupResponse(BaseModel):
    id: UUID
    business_name: str
    signup_status: str
    operating_credit_balance: int
    promo_credit_balance: int
    active_credit_balance: int
    created_at: datetime


class BookingResponse(BaseModel):
    id: UUID
    status: str
    player_name: str | None
    player_email: str | None
    player_phone: str | None
    court_id: UUID
    owner_id: UUID
    requested_date: str | None
    requested_time: str | None
    party_size: int
    open_play: bool
    notes: str | None
    admin_notes: str | None
    credit_charged_at: datetime | None
    created_at: datetime


class AdminOwnerItem(BaseModel):
    id: UUID
    business_name: str
    contact_name: str | None
    email: str
    phone: str | None
    city: str | None
    signup_status: str
    operating_credit_balance: int
    promo_credit_balance: int
    active_credit_balance: int
    court_count: int
    booking_count: int
    created_at: datetime


class AdminOwnerPage(BaseModel):
    items: list[AdminOwnerItem]
    total_count: int


class AdminBookingItem(BaseModel):
    id: UUID
    status: str
    player_name: str | None
    player_email: str | None
    player_phone: str | None
    court_id: UUID
    court_name: str
    owner_id: UUID
    owner_business_name: str
    requested_date: str | None
    requested_time: str | None
    party_size: int
    open_play: bool
    payment_reference: str | None
    notes: str | None
    admin_notes: str | None
    credit_charged_at: datetime | None
    created_at: datetime


class AdminBookingPage(BaseModel):
    items: list[AdminBookingItem]
    total_count: int


class ActivityLogItem(BaseModel):
    id: UUID
    actor_label: str
    action: str
    entity_type: str
    entity_id: UUID | None
    message: str
    details: dict | None
    created_at: datetime

    class Config:
        from_attributes = True


class ActivityLogPage(BaseModel):
    items: list[ActivityLogItem]
    total_count: int


class DashboardCounts(BaseModel):
    owner_count: int
    pending_owner_count: int
    court_count: int
    booking_count: int
    pending_booking_count: int
    confirmed_booking_count: int
    completed_booking_count: int
    total_operating_credits: int
    total_promo_credits: int
