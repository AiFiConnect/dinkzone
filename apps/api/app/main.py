from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.deps import get_db
from app.models import Booking, BookingStatus, Court, CourtOwner, CreditLedger
from app.schemas import BookingCreate, CourtCreate, CreditTopupRequest, HealthResponse, LedgerItem
from app.services.credits import burn_booking_credit, topup_credits

app = FastAPI(title=settings.app_name)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", app=settings.app_name, env=settings.app_env)


@app.post("/owners/{owner_id}/credits/topup", response_model=LedgerItem)
def owner_credit_topup(owner_id: str, payload: CreditTopupRequest, db: Session = Depends(get_db)):
    owner = db.get(CourtOwner, payload.owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Court owner not found")
    try:
        return topup_credits(db, owner, payload.amount, payload.memo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/courts")
def create_court(payload: CourtCreate, db: Session = Depends(get_db)):
    owner = db.get(CourtOwner, payload.owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Court owner not found")

    court = Court(
        owner_id=payload.owner_id,
        name=payload.name,
        location=payload.location,
        hourly_rate=payload.hourly_rate,
        dz_credit_burn_per_booking=payload.dz_credit_burn_per_booking,
    )
    db.add(court)
    db.commit()
    db.refresh(court)
    return {"id": str(court.id), "name": court.name}


@app.post("/bookings")
def create_booking(payload: BookingCreate, db: Session = Depends(get_db)):
    court = db.get(Court, payload.court_id)
    owner = db.get(CourtOwner, payload.owner_id)

    if not court or not owner:
        raise HTTPException(status_code=404, detail="Court or owner not found")

    booking = Booking(
        player_id=payload.player_id,
        court_id=payload.court_id,
        owner_id=payload.owner_id,
        payment_reference=payload.payment_reference,
        notes=payload.notes,
        status=BookingStatus.CONFIRMED,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)

    try:
        ledger = burn_booking_credit(
            db,
            owner,
            booking.id,
            court.dz_credit_burn_per_booking,
            memo=f"Credit burn for booking {booking.id}",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "booking_id": str(booking.id),
        "status": booking.status.value,
        "credit_balance_after": ledger.balance_after,
    }


@app.get("/owners/{owner_id}/ledger", response_model=list[LedgerItem])
def get_owner_ledger(owner_id: str, db: Session = Depends(get_db)):
    stmt = select(CreditLedger).where(CreditLedger.owner_id == owner_id).order_by(CreditLedger.created_at.desc())
    return list(db.scalars(stmt).all())

