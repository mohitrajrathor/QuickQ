from datetime import UTC, datetime

from sqlmodel import JSON, Column, DateTime, Field, SQLModel


class PlatformSettingRow(SQLModel, table=True):
    """Single-row table (id=1) holding admin-editable runtime settings as JSON."""

    __tablename__ = "platform_settings"

    id: int = Field(default=1, primary_key=True)
    data: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
