"""failed identity verifications, counted per sign-in email across conversations

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Keyed by a hash of the normalised email, not by customer: emails with no account are
    # counted and locked the same way (a lock must not reveal who is a customer), and those
    # emails are never stored. No FK, so re-seeding the demo CRM doesn't depend on it.
    op.execute("""
        CREATE TABLE verification_failures (
            id          bigserial PRIMARY KEY,
            email_hash  text NOT NULL,
            session_id  text NOT NULL,
            failed_at   timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute(
        "CREATE INDEX verification_failures_recent "
        "ON verification_failures (email_hash, failed_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE verification_failures")
