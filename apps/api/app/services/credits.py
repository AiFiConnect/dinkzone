from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.models import CourtOwner, CreditBucket, CreditLedger, CreditTxnType


BOOKING_CONFIRMATION_CREDIT_CHARGE = 15


def _sync_legacy_active_balance(owner: CourtOwner) -> None:
    owner.active_credit_balance = owner.operating_credit_balance + owner.promo_credit_balance


def total_available_credits(owner: CourtOwner) -> int:
    return owner.operating_credit_balance + owner.promo_credit_balance


def topup_credits(
    db: Session,
    owner: CourtOwner,
    amount: int,
    memo: str | None = None,
    *,
    bucket: CreditBucket = CreditBucket.OPERATING,
    actor_label: str | None = None,
) -> CreditLedger:
    if amount <= 0:
        raise ValueError("Topup amount must be positive")

    if bucket == CreditBucket.PROMO:
        owner.promo_credit_balance += amount
    else:
        owner.operating_credit_balance += amount

    _sync_legacy_active_balance(owner)
    ledger = CreditLedger(
        owner_id=owner.id,
        txn_type=CreditTxnType.TOPUP,
        credit_bucket=bucket,
        amount=amount,
        balance_after=owner.active_credit_balance,
        memo=memo,
        actor_label=actor_label,
    )
    db.add(ledger)
    db.add(owner)
    db.commit()
    db.refresh(ledger)
    return ledger


def burn_booking_credit(
    db: Session,
    owner: CourtOwner,
    booking_id,
    amount: int,
    memo: str | None = None,
    *,
    actor_label: str | None = None,
) -> Sequence[CreditLedger]:
    if amount <= 0:
        raise ValueError("Burn amount must be positive")
    if total_available_credits(owner) < amount:
        raise ValueError("Insufficient DZ Credits")

    remaining = amount
    ledger_entries: list[CreditLedger] = []
    promo_burn = min(owner.promo_credit_balance, remaining)
    if promo_burn:
        owner.promo_credit_balance -= promo_burn
        remaining -= promo_burn
        _sync_legacy_active_balance(owner)
        ledger_entries.append(
            CreditLedger(
                owner_id=owner.id,
                booking_id=booking_id,
                txn_type=CreditTxnType.BURN,
                credit_bucket=CreditBucket.PROMO,
                amount=-promo_burn,
                balance_after=owner.active_credit_balance,
                memo=memo,
                actor_label=actor_label,
            )
        )

    if remaining:
        owner.operating_credit_balance -= remaining
        _sync_legacy_active_balance(owner)
        ledger_entries.append(
            CreditLedger(
                owner_id=owner.id,
                booking_id=booking_id,
                txn_type=CreditTxnType.BURN,
                credit_bucket=CreditBucket.OPERATING,
                amount=-remaining,
                balance_after=owner.active_credit_balance,
                memo=memo,
                actor_label=actor_label,
            )
        )

    for ledger in ledger_entries:
        db.add(ledger)
    db.add(owner)
    db.commit()
    for ledger in ledger_entries:
        db.refresh(ledger)
    return ledger_entries
