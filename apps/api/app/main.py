import uuid
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.config import settings
from app.deps import get_db
from app.models import (
    ActivityLog,
    Booking,
    BookingStatus,
    Court,
    CourtOwner,
    CreditBucket,
    CreditLedger,
    OwnerSignupStatus,
    User,
    UserRole,
)
from app.schemas import (
    ActivityLogPage,
    AdminBookingItem,
    AdminBookingPage,
    AdminOwnerItem,
    AdminOwnerPage,
    BookingCreate,
    BookingRequestCreate,
    BookingResponse,
    BookingStatusUpdate,
    CourtCreate,
    CreditTopupRequest,
    DashboardCounts,
    HealthResponse,
    LedgerItem,
    OwnerSignupCreate,
    OwnerSignupResponse,
    OwnerStatusUpdate,
    PublicCourtItem,
)
from app.services.credits import BOOKING_CONFIRMATION_CREDIT_CHARGE, burn_booking_credit, topup_credits

app = FastAPI(title=settings.app_name)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _actor(actor_label: str | None) -> str:
    return actor_label.strip() if actor_label and actor_label.strip() else "manual-operator"


def _log_activity(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: UUID | None,
    message: str,
    actor_label: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        ActivityLog(
            actor_label=_actor(actor_label),
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            message=message,
            details=details,
        )
    )


def _sync_owner_active_balance(owner: CourtOwner) -> None:
    owner.active_credit_balance = owner.operating_credit_balance + owner.promo_credit_balance


def _booking_response(booking: Booking) -> BookingResponse:
    return BookingResponse(
        id=booking.id,
        status=booking.status.value,
        player_name=booking.player_name,
        player_email=booking.player_email,
        player_phone=booking.player_phone,
        court_id=booking.court_id,
        owner_id=booking.owner_id,
        requested_date=booking.requested_date,
        requested_time=booking.requested_time,
        party_size=booking.party_size,
        open_play=booking.open_play,
        notes=booking.notes,
        admin_notes=booking.admin_notes,
        credit_charged_at=booking.credit_charged_at,
        created_at=booking.created_at,
    )


def _owner_signup_response(owner: CourtOwner) -> OwnerSignupResponse:
    return OwnerSignupResponse(
        id=owner.id,
        business_name=owner.business_name,
        signup_status=owner.signup_status.value,
        operating_credit_balance=owner.operating_credit_balance,
        promo_credit_balance=owner.promo_credit_balance,
        active_credit_balance=owner.active_credit_balance,
        created_at=owner.created_at,
    )


def _get_or_create_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    role: UserRole,
    password_hash: str = "manual-first",
) -> User:
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        if existing.full_name != full_name:
            existing.full_name = full_name
        return existing

    user = User(email=email, full_name=full_name, role=role, password_hash=password_hash)
    db.add(user)
    db.flush()
    return user


def _ensure_launch_hub(db: Session) -> tuple[CourtOwner, Court]:
    created_records = False
    owner = db.scalar(select(CourtOwner).where(CourtOwner.business_name == "GameChanger Sports Facility"))
    if not owner:
        user = _get_or_create_user(
            db,
            email="gamechanger@dinkzone.local",
            full_name="GameChanger Sports Facility",
            role=UserRole.OWNER,
        )
        owner = CourtOwner(
            user_id=user.id,
            business_name="GameChanger Sports Facility",
            contact_name="GameChanger Ops",
            city="Flagship launch hub",
            signup_status=OwnerSignupStatus.ACTIVE,
            facility_notes="Flagship DinkZone launch hub with 9 pickleball courts.",
        )
        db.add(owner)
        db.flush()
        created_records = True
        _log_activity(
            db,
            action="launch_hub_seeded",
            entity_type="owner",
            entity_id=owner.id,
            message="GameChanger launch hub owner seeded for manual launch operations",
            actor_label="system",
        )

    existing_courts = list(
        db.scalars(
            select(Court).where(Court.owner_id == owner.id, Court.is_active.is_(True)).order_by(Court.name)
        ).all()
    )
    existing_names = {court.name for court in existing_courts}

    for court_number in range(1, 10):
        court_name = f"GameChanger Court {court_number}"
        if court_name in existing_names:
            continue
        court = Court(
            owner_id=owner.id,
            name=court_name,
            location="GameChanger Sports Facility",
            hourly_rate=0,
            dz_credit_burn_per_booking=BOOKING_CONFIRMATION_CREDIT_CHARGE,
        )
        db.add(court)
        db.flush()
        existing_courts.append(court)
        created_records = True
        _log_activity(
            db,
            action="launch_court_seeded",
            entity_type="court",
            entity_id=court.id,
            message=f"{court_name} seeded for launch booking intake",
            actor_label="system",
        )

    if created_records:
        db.commit()
        db.refresh(owner)
        for court in existing_courts:
            db.refresh(court)

    existing_courts.sort(key=lambda court: court.name)
    return owner, existing_courts[0]


def _select_public_court(db: Session, court_id: UUID | None) -> Court:
    if court_id:
        court = db.get(Court, court_id)
        if not court or not court.is_active:
            raise HTTPException(status_code=404, detail="Court not found")
        return court

    court = db.scalar(select(Court).where(Court.is_active.is_(True)).order_by(Court.created_at))
    if court:
        return court

    _, launch_court = _ensure_launch_hub(db)
    return launch_court


def _apply_order(stmt, sort_col, sort_dir: str):
    order = desc(sort_col) if sort_dir == "desc" else asc(sort_col)
    return stmt.order_by(order)


def _court_booking_credit_charge(court: Court | None) -> int:
    if court and court.dz_credit_burn_per_booking > 0:
        return court.dz_credit_burn_per_booking
    return BOOKING_CONFIRMATION_CREDIT_CHARGE


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", app=settings.app_name, env=settings.app_env)


@app.get("/courts/public", response_model=list[PublicCourtItem])
def list_public_courts(db: Session = Depends(get_db)):
    _ensure_launch_hub(db)
    stmt = (
        select(Court, CourtOwner.business_name)
        .join(CourtOwner, Court.owner_id == CourtOwner.id)
        .where(Court.is_active.is_(True))
        .order_by(Court.created_at)
    )
    return [
        PublicCourtItem(
            id=court.id,
            owner_id=court.owner_id,
            name=court.name,
            location=court.location,
            hourly_rate=float(court.hourly_rate),
            dz_credit_burn_per_booking=court.dz_credit_burn_per_booking,
            owner_business_name=business_name,
        )
        for court, business_name in db.execute(stmt).all()
    ]


@app.post("/owner-signups", response_model=OwnerSignupResponse)
def create_owner_signup(payload: OwnerSignupCreate, db: Session = Depends(get_db)):
    user = _get_or_create_user(db, email=str(payload.email), full_name=payload.contact_name, role=UserRole.OWNER)
    owner = db.scalar(select(CourtOwner).where(CourtOwner.user_id == user.id))
    if owner:
        owner.business_name = payload.business_name
        owner.contact_name = payload.contact_name
        owner.phone = payload.phone
        owner.city = payload.city
        owner.facility_address = payload.facility_address
        owner.facility_notes = payload.facility_notes
        message = f"Owner signup updated for {owner.business_name}"
        action = "owner_signup_updated"
    else:
        owner = CourtOwner(
            user_id=user.id,
            business_name=payload.business_name,
            contact_name=payload.contact_name,
            phone=payload.phone,
            city=payload.city,
            facility_address=payload.facility_address,
            facility_notes=payload.facility_notes,
            signup_status=OwnerSignupStatus.PENDING,
            launch_promo_started_at=datetime.utcnow(),
            launch_promo_milestone="signup_received",
        )
        db.add(owner)
        db.flush()
        message = f"Owner signup received for {owner.business_name}"
        action = "owner_signup_created"

    _sync_owner_active_balance(owner)
    _log_activity(
        db,
        action=action,
        entity_type="owner",
        entity_id=owner.id,
        message=message,
        actor_label="public-owner-form",
        details={"email": str(payload.email), "city": payload.city},
    )
    db.commit()
    db.refresh(owner)
    return _owner_signup_response(owner)


@app.post("/booking-requests", response_model=BookingResponse)
def create_booking_request(payload: BookingRequestCreate, db: Session = Depends(get_db)):
    court = _select_public_court(db, payload.court_id)
    player_id: UUID | None = None
    if payload.player_email:
        player = _get_or_create_user(
            db,
            email=str(payload.player_email),
            full_name=payload.player_name,
            role=UserRole.PLAYER,
            password_hash="manual-request",
        )
        player_id = player.id

    booking = Booking(
        player_id=player_id,
        court_id=court.id,
        owner_id=court.owner_id,
        status=BookingStatus.PENDING,
        player_name=payload.player_name,
        player_email=str(payload.player_email) if payload.player_email else None,
        player_phone=payload.player_phone,
        requested_date=payload.requested_date,
        requested_time=payload.requested_time,
        party_size=payload.party_size,
        open_play=payload.open_play,
        notes=payload.notes,
    )
    db.add(booking)
    db.flush()
    _log_activity(
        db,
        action="booking_request_created",
        entity_type="booking",
        entity_id=booking.id,
        message=f"Booking request received for {payload.player_name}",
        actor_label="public-booking-form",
        details={"court_id": str(court.id), "open_play": payload.open_play},
    )
    db.commit()
    db.refresh(booking)
    return _booking_response(booking)


@app.post("/owners/{owner_id}/credits/topup", response_model=LedgerItem)
def owner_credit_topup(owner_id: UUID, payload: CreditTopupRequest, db: Session = Depends(get_db)):
    if payload.owner_id and payload.owner_id != owner_id:
        raise HTTPException(status_code=400, detail="Payload owner_id does not match path owner_id")

    owner = db.get(CourtOwner, owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Court owner not found")
    try:
        ledger = topup_credits(
            db,
            owner,
            payload.amount,
            payload.memo,
            bucket=CreditBucket(payload.bucket),
            actor_label=_actor(payload.actor_label),
        )
        _log_activity(
            db,
            action="owner_credit_topup",
            entity_type="owner",
            entity_id=owner.id,
            message=f"{payload.amount} {payload.bucket} credits topped up for {owner.business_name}",
            actor_label=payload.actor_label,
            details={"bucket": payload.bucket, "amount": payload.amount},
        )
        db.commit()
        db.refresh(ledger)
        return ledger
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/admin/owners/{owner_id}/credits/topup", response_model=LedgerItem)
def admin_owner_credit_topup(owner_id: UUID, payload: CreditTopupRequest, db: Session = Depends(get_db)):
    return owner_credit_topup(owner_id, payload, db)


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
    db.flush()
    _log_activity(
        db,
        action="court_created",
        entity_type="court",
        entity_id=court.id,
        message=f"Court created: {court.name}",
        actor_label="manual-operator",
        details={"owner_id": str(owner.id)},
    )
    db.commit()
    db.refresh(court)
    return {"id": str(court.id), "name": court.name}


@app.post("/bookings")
def create_booking(payload: BookingCreate, db: Session = Depends(get_db)):
    court = db.get(Court, payload.court_id)
    owner = db.get(CourtOwner, payload.owner_id)
    player = db.get(User, payload.player_id)

    if not court or not owner:
        raise HTTPException(status_code=404, detail="Court or owner not found")
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    if court.owner_id != owner.id:
        raise HTTPException(status_code=400, detail="Court does not belong to owner")

    booking = Booking(
        id=uuid.uuid4(),
        player_id=payload.player_id,
        court_id=payload.court_id,
        owner_id=payload.owner_id,
        payment_reference=payload.payment_reference,
        notes=payload.notes,
        status=BookingStatus.CONFIRMED,
        player_name=player.full_name,
        player_email=player.email,
        party_size=1,
        confirmed_at=datetime.utcnow(),
        credit_charged_at=datetime.utcnow(),
    )
    db.add(booking)
    try:
        credit_charge = _court_booking_credit_charge(court)
        ledger_entries = burn_booking_credit(
            db,
            owner,
            booking.id,
            credit_charge,
            memo=f"{credit_charge}-credit confirmed booking charge for {booking.id}",
            actor_label="legacy-bookings-api",
        )
        _log_activity(
            db,
            action="booking_confirmed",
            entity_type="booking",
            entity_id=booking.id,
            message=f"Booking confirmed and charged for {player.full_name}",
            actor_label="legacy-bookings-api",
            details={"ledger_ids": [str(entry.id) for entry in ledger_entries]},
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.refresh(booking)
    return {
        "booking_id": str(booking.id),
        "status": booking.status.value,
        "credit_balance_after": owner.active_credit_balance,
    }


@app.patch("/admin/bookings/{booking_id}/status", response_model=BookingResponse)
def update_booking_status(booking_id: UUID, payload: BookingStatusUpdate, db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    owner = db.get(CourtOwner, booking.owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Court owner not found")
    court = db.get(Court, booking.court_id)
    if not court:
        raise HTTPException(status_code=404, detail="Court not found")

    previous_status = booking.status.value
    next_status = BookingStatus(payload.status)
    now = datetime.utcnow()

    try:
        if next_status in {BookingStatus.CONFIRMED, BookingStatus.COMPLETED} and booking.credit_charged_at is None:
            credit_charge = _court_booking_credit_charge(court)
            burn_booking_credit(
                db,
                owner,
                booking.id,
                credit_charge,
                memo=f"{credit_charge}-credit confirmed booking charge for {booking.id}",
                actor_label=_actor(payload.actor_label),
            )
            booking.credit_charged_at = now

        booking.status = next_status
        if payload.admin_notes is not None:
            booking.admin_notes = payload.admin_notes
        if next_status == BookingStatus.CONFIRMED and booking.confirmed_at is None:
            booking.confirmed_at = now
        if next_status == BookingStatus.CANCELLED and booking.cancelled_at is None:
            booking.cancelled_at = now
        if next_status == BookingStatus.COMPLETED and booking.completed_at is None:
            booking.completed_at = now
        _log_activity(
            db,
            action="booking_status_updated",
            entity_type="booking",
            entity_id=booking.id,
            message=f"Booking moved from {previous_status} to {next_status.value}",
            actor_label=payload.actor_label,
            details={"previous_status": previous_status, "next_status": next_status.value},
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.refresh(booking)
    return _booking_response(booking)


@app.patch("/admin/owners/{owner_id}/status", response_model=OwnerSignupResponse)
def update_owner_status(owner_id: UUID, payload: OwnerStatusUpdate, db: Session = Depends(get_db)):
    owner = db.get(CourtOwner, owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Court owner not found")

    previous_status = owner.signup_status.value
    owner.signup_status = OwnerSignupStatus(payload.status)
    _log_activity(
        db,
        action="owner_status_updated",
        entity_type="owner",
        entity_id=owner.id,
        message=f"Owner moved from {previous_status} to {payload.status}",
        actor_label=payload.actor_label,
        details={"previous_status": previous_status, "next_status": payload.status},
    )
    db.commit()
    db.refresh(owner)
    return _owner_signup_response(owner)


@app.get("/owners/{owner_id}/ledger", response_model=list[LedgerItem])
def get_owner_ledger(owner_id: UUID, db: Session = Depends(get_db)):
    stmt = select(CreditLedger).where(CreditLedger.owner_id == owner_id).order_by(CreditLedger.created_at.desc())
    return list(db.scalars(stmt).all())


@app.get("/admin/dashboard", response_model=DashboardCounts)
def admin_dashboard(db: Session = Depends(get_db)):
    return DashboardCounts(
        owner_count=db.scalar(select(func.count(CourtOwner.id))) or 0,
        pending_owner_count=db.scalar(
            select(func.count(CourtOwner.id)).where(CourtOwner.signup_status == OwnerSignupStatus.PENDING)
        )
        or 0,
        court_count=db.scalar(select(func.count(Court.id))) or 0,
        booking_count=db.scalar(select(func.count(Booking.id))) or 0,
        pending_booking_count=db.scalar(
            select(func.count(Booking.id)).where(Booking.status == BookingStatus.PENDING)
        )
        or 0,
        confirmed_booking_count=db.scalar(
            select(func.count(Booking.id)).where(Booking.status == BookingStatus.CONFIRMED)
        )
        or 0,
        completed_booking_count=db.scalar(
            select(func.count(Booking.id)).where(Booking.status == BookingStatus.COMPLETED)
        )
        or 0,
        total_operating_credits=db.scalar(select(func.coalesce(func.sum(CourtOwner.operating_credit_balance), 0))) or 0,
        total_promo_credits=db.scalar(select(func.coalesce(func.sum(CourtOwner.promo_credit_balance), 0))) or 0,
    )


@app.get("/admin/owners", response_model=AdminOwnerPage)
def admin_list_owners(
    db: Session = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    search: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
):
    sort_columns = {
        "created_at": CourtOwner.created_at,
        "business_name": CourtOwner.business_name,
        "city": CourtOwner.city,
        "signup_status": CourtOwner.signup_status,
        "operating_credit_balance": CourtOwner.operating_credit_balance,
        "promo_credit_balance": CourtOwner.promo_credit_balance,
        "email": User.email,
    }
    sort_col = sort_columns.get(sort_by, CourtOwner.created_at)
    filters = []
    if search:
        pattern = f"%{search}%"
        filters.append(
            or_(
                CourtOwner.business_name.ilike(pattern),
                CourtOwner.contact_name.ilike(pattern),
                CourtOwner.phone.ilike(pattern),
                CourtOwner.city.ilike(pattern),
                User.email.ilike(pattern),
            )
        )

    count_stmt = select(func.count(CourtOwner.id)).join(User, CourtOwner.user_id == User.id)
    stmt = select(CourtOwner, User.email).join(User, CourtOwner.user_id == User.id)
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)
    total_count = db.scalar(count_stmt) or 0
    rows = db.execute(_apply_order(stmt, sort_col, sort_dir).offset(offset).limit(limit)).all()

    items = []
    for owner, email in rows:
        court_count = db.scalar(select(func.count(Court.id)).where(Court.owner_id == owner.id)) or 0
        booking_count = db.scalar(select(func.count(Booking.id)).where(Booking.owner_id == owner.id)) or 0
        items.append(
            AdminOwnerItem(
                id=owner.id,
                business_name=owner.business_name,
                contact_name=owner.contact_name,
                email=email,
                phone=owner.phone,
                city=owner.city,
                signup_status=owner.signup_status.value,
                operating_credit_balance=owner.operating_credit_balance,
                promo_credit_balance=owner.promo_credit_balance,
                active_credit_balance=owner.active_credit_balance,
                court_count=court_count,
                booking_count=booking_count,
                created_at=owner.created_at,
            )
        )
    return AdminOwnerPage(items=items, total_count=total_count)


@app.get("/admin/bookings", response_model=AdminBookingPage)
def admin_list_bookings(
    db: Session = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    search: str | None = None,
    status: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
):
    Player = aliased(User)
    sort_columns = {
        "created_at": Booking.created_at,
        "status": Booking.status,
        "requested_date": Booking.requested_date,
        "player_name": Booking.player_name,
        "court_name": Court.name,
        "owner_business_name": CourtOwner.business_name,
    }
    sort_col = sort_columns.get(sort_by, Booking.created_at)
    filters = []
    if status:
        try:
            filters.append(Booking.status == BookingStatus(status))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid booking status") from exc
    if search:
        pattern = f"%{search}%"
        filters.append(
            or_(
                Booking.player_name.ilike(pattern),
                Booking.player_email.ilike(pattern),
                Booking.player_phone.ilike(pattern),
                Booking.notes.ilike(pattern),
                Court.name.ilike(pattern),
                CourtOwner.business_name.ilike(pattern),
                Player.email.ilike(pattern),
                Player.full_name.ilike(pattern),
            )
        )

    base_from = (
        select(Booking.id)
        .join(Court, Booking.court_id == Court.id)
        .join(CourtOwner, Booking.owner_id == CourtOwner.id)
        .outerjoin(Player, Booking.player_id == Player.id)
    )
    stmt = (
        select(Booking, Court.name, CourtOwner.business_name, Player.email, Player.full_name)
        .join(Court, Booking.court_id == Court.id)
        .join(CourtOwner, Booking.owner_id == CourtOwner.id)
        .outerjoin(Player, Booking.player_id == Player.id)
    )
    if filters:
        base_from = base_from.where(*filters)
        stmt = stmt.where(*filters)

    total_count = db.scalar(select(func.count()).select_from(base_from.subquery())) or 0
    rows = db.execute(_apply_order(stmt, sort_col, sort_dir).offset(offset).limit(limit)).all()
    items = [
        AdminBookingItem(
            id=booking.id,
            status=booking.status.value,
            player_name=booking.player_name or fallback_name,
            player_email=booking.player_email or fallback_email,
            player_phone=booking.player_phone,
            court_id=booking.court_id,
            court_name=court_name,
            owner_id=booking.owner_id,
            owner_business_name=owner_business_name,
            requested_date=booking.requested_date,
            requested_time=booking.requested_time,
            party_size=booking.party_size,
            open_play=booking.open_play,
            payment_reference=booking.payment_reference,
            notes=booking.notes,
            admin_notes=booking.admin_notes,
            credit_charged_at=booking.credit_charged_at,
            created_at=booking.created_at,
        )
        for booking, court_name, owner_business_name, fallback_email, fallback_name in rows
    ]
    return AdminBookingPage(items=items, total_count=total_count)


@app.get("/admin/activity", response_model=ActivityLogPage)
def admin_activity(
    db: Session = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = None,
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
):
    filters = []
    if search:
        pattern = f"%{search}%"
        filters.append(
            or_(
                ActivityLog.action.ilike(pattern),
                ActivityLog.entity_type.ilike(pattern),
                ActivityLog.message.ilike(pattern),
                ActivityLog.actor_label.ilike(pattern),
            )
        )

    count_stmt = select(func.count(ActivityLog.id))
    stmt = select(ActivityLog)
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)
    total_count = db.scalar(count_stmt) or 0
    rows = db.scalars(_apply_order(stmt, ActivityLog.created_at, sort_dir).offset(offset).limit(limit)).all()
    return ActivityLogPage(items=list(rows), total_count=total_count)
