"""Add durable source-bound analysis and Gate 1 selection storage."""

from alembic import op
from backend.storage.state_schema import selection_metadata

revision = "0003_issue_selection"
down_revision = "0002_input"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in selection_metadata.sorted_tables:
        table.create(op.get_bind(), checkfirst=False)
