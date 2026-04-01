from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr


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
    dz_credit_burn_per_booking: int = 1


class BookingCreate(BaseModel):
    player_id: UUID
    court_id: UUID
    owner_id: UUID
    payment_reference: str | None = None
    notes: str | None = None


class CreditTopupRequest(BaseModel):
    owner_id: UUID
    amount: int
    memo: str | None = None


class LedgerItem(BaseModel):
    id: UUID
    owner_id: UUID
    booking_id: UUID | None
    txn_type: str
    amount: int
    balance_after: int
    memo: str | None
    created_at: datetime

    class Config:
        from_attributes = True

