from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0002_admin_operator_flows"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    owner_status_enum = sa.Enum(
        "pending",
        "contacted",
        "approved",
        "rejected",
        "active",
        name="ownersignupstatus",
    )
    credit_bucket_enum = sa.Enum("operating", "promo", name="creditbucket")
    owner_status_enum.create(op.get_bind(), checkfirst=True)
    credit_bucket_enum.create(op.get_bind(), checkfirst=True)

    op.add_column("court_owners", sa.Column("contact_name", sa.String(length=255), nullable=True))
    op.add_column("court_owners", sa.Column("phone", sa.String(length=80), nullable=True))
    op.add_column("court_owners", sa.Column("city", sa.String(length=120), nullable=True))
    op.add_column("court_owners", sa.Column("facility_address", sa.String(length=255), nullable=True))
    op.add_column("court_owners", sa.Column("facility_notes", sa.Text(), nullable=True))
    op.add_column(
        "court_owners",
        sa.Column("signup_status", owner_status_enum, nullable=False, server_default="pending"),
    )
    op.add_column(
        "court_owners",
        sa.Column("operating_credit_balance", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "court_owners",
        sa.Column("promo_credit_balance", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute("UPDATE court_owners SET operating_credit_balance = active_credit_balance")
    op.add_column("court_owners", sa.Column("launch_promo_started_at", sa.DateTime(), nullable=True))
    op.add_column("court_owners", sa.Column("launch_promo_milestone", sa.String(length=120), nullable=True))

    op.execute("UPDATE courts SET dz_credit_burn_per_booking = 15 WHERE dz_credit_burn_per_booking = 1")
    op.alter_column(
        "courts",
        "dz_credit_burn_per_booking",
        existing_type=sa.Integer(),
        existing_nullable=False,
        server_default="15",
    )
    op.alter_column("bookings", "player_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True)
    op.add_column("bookings", sa.Column("player_name", sa.String(length=255), nullable=True))
    op.add_column("bookings", sa.Column("player_email", sa.String(length=255), nullable=True))
    op.add_column("bookings", sa.Column("player_phone", sa.String(length=80), nullable=True))
    op.add_column("bookings", sa.Column("requested_date", sa.String(length=40), nullable=True))
    op.add_column("bookings", sa.Column("requested_time", sa.String(length=40), nullable=True))
    op.add_column("bookings", sa.Column("party_size", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("bookings", sa.Column("open_play", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("bookings", sa.Column("admin_notes", sa.Text(), nullable=True))
    op.add_column("bookings", sa.Column("confirmed_at", sa.DateTime(), nullable=True))
    op.add_column("bookings", sa.Column("cancelled_at", sa.DateTime(), nullable=True))
    op.add_column("bookings", sa.Column("completed_at", sa.DateTime(), nullable=True))
    op.add_column("bookings", sa.Column("credit_charged_at", sa.DateTime(), nullable=True))
    op.execute(
        """
        UPDATE bookings
        SET credit_charged_at = ledger.first_burn_at
        FROM (
            SELECT booking_id, MIN(created_at) AS first_burn_at
            FROM credit_ledger
            WHERE booking_id IS NOT NULL
              AND txn_type = 'burn'
            GROUP BY booking_id
        ) AS ledger
        WHERE bookings.id = ledger.booking_id
          AND bookings.status IN ('confirmed', 'completed')
          AND bookings.credit_charged_at IS NULL
        """
    )

    op.add_column(
        "credit_ledger",
        sa.Column("credit_bucket", credit_bucket_enum, nullable=False, server_default="operating"),
    )
    op.add_column("credit_ledger", sa.Column("actor_label", sa.String(length=120), nullable=True))

    op.create_table(
        "activity_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("actor_label", sa.String(length=120), nullable=False, server_default="system"),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("message", sa.String(length=255), nullable=False),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_activity_logs_action", "activity_logs", ["action"], unique=False)
    op.create_index("ix_activity_logs_entity_type", "activity_logs", ["entity_type"], unique=False)
    op.create_index("ix_activity_logs_entity_id", "activity_logs", ["entity_id"], unique=False)
    op.create_index("ix_activity_logs_created_at", "activity_logs", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_activity_logs_created_at", table_name="activity_logs")
    op.drop_index("ix_activity_logs_entity_id", table_name="activity_logs")
    op.drop_index("ix_activity_logs_entity_type", table_name="activity_logs")
    op.drop_index("ix_activity_logs_action", table_name="activity_logs")
    op.drop_table("activity_logs")

    op.drop_column("credit_ledger", "actor_label")
    op.drop_column("credit_ledger", "credit_bucket")

    op.drop_column("bookings", "credit_charged_at")
    op.drop_column("bookings", "completed_at")
    op.drop_column("bookings", "cancelled_at")
    op.drop_column("bookings", "confirmed_at")
    op.drop_column("bookings", "admin_notes")
    op.drop_column("bookings", "open_play")
    op.drop_column("bookings", "party_size")
    op.drop_column("bookings", "requested_time")
    op.drop_column("bookings", "requested_date")
    op.drop_column("bookings", "player_phone")
    op.drop_column("bookings", "player_email")
    op.drop_column("bookings", "player_name")
    op.alter_column("bookings", "player_id", existing_type=postgresql.UUID(as_uuid=True), nullable=False)
    op.alter_column(
        "courts",
        "dz_credit_burn_per_booking",
        existing_type=sa.Integer(),
        existing_nullable=False,
        server_default="1",
    )

    op.drop_column("court_owners", "launch_promo_milestone")
    op.drop_column("court_owners", "launch_promo_started_at")
    op.drop_column("court_owners", "promo_credit_balance")
    op.drop_column("court_owners", "operating_credit_balance")
    op.drop_column("court_owners", "signup_status")
    op.drop_column("court_owners", "facility_notes")
    op.drop_column("court_owners", "facility_address")
    op.drop_column("court_owners", "city")
    op.drop_column("court_owners", "phone")
    op.drop_column("court_owners", "contact_name")

    sa.Enum(name="creditbucket").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="ownersignupstatus").drop(op.get_bind(), checkfirst=True)
