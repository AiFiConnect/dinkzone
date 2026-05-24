# DinkZone Continuation Notes

## Project Mode

- Continue from the current locked DinkZone state. Do not restart from zero.
- Preserve the locked business model: AIFI TECH is the SaaS/system provider, DinkZone is the marketplace/platform company, and GameChanger Sports Facility is the flagship launch hub.
- Keep the existing FastAPI, SQLAlchemy/Alembic, and Next.js architecture unless a change is strictly required.
- Preserve backward compatibility for existing API flows.

## Locked MVP Priorities

- Manual-first admin/operator workflows should remain the highest priority.
- Owner signups, player booking requests, status changes, activity logging, dashboard counts, table pagination/search/sort, and credit charging should stay wired to real persistence.
- Credit logic must remain immutable-ledger based, with separate operating and promo credits, promo-first deduction, and per-court booking burn rates with 15 credits as the fallback default.
- Before starting local services, check ports `8100` and `3000`; do not kill unrelated processes.
