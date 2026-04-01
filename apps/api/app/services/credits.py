from sqlalchemy.orm import Session

from app.models import CourtOwner, CreditLedger, CreditTxnType


def topup_credits(db: Session, owner: CourtOwner, amount: int, memo: str | None = None) -> CreditLedger:
    if amount <= 0:
        raise ValueError("Topup amount must be positive")

    owner.active_credit_balance += amount
    ledger = CreditLedger(
        owner_id=owner.id,
        txn_type=CreditTxnType.TOPUP,
        amount=amount,
        balance_after=owner.active_credit_balance,
        memo=memo,
    )
    db.add(ledger)
    db.add(owner)
    db.commit()
    db.refresh(ledger)
    return ledger


def burn_booking_credit(db: Session, owner: CourtOwner, booking_id, amount: int, memo: str | None = None) -> CreditLedger:
    if amount <= 0:
        raise ValueError("Burn amount must be positive")
    if owner.active_credit_balance < amount:
        raise ValueError("Insufficient DZ Credits")

    owner.active_credit_balance -= amount
    ledger = CreditLedger(
        owner_id=owner.id,
        booking_id=booking_id,
        txn_type=CreditTxnType.BURN,
        amount=-amount,
        balance_after=owner.active_credit_balance,
        memo=memo,
    )
    db.add(ledger)
    db.add(owner)
    db.commit()
    db.refresh(ledger)
    return ledger

