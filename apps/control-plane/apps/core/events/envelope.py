from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class EventEnvelope:
    event_id: UUID
    event_type: str
    schema_version: int
    occurred_at: datetime
    aggregate_id: UUID
    sequence: int

    aggregate_type: str
    

    payload: dict
    published_at: datetime | None = None
    organization_id: UUID | None = None
    correlation_id: UUID | None = None
    causation_id: UUID | None = None

    def __post_init__(self):
        if not self.event_type or not self.event_type.strip():
            raise ValueError("event_type cannot be empty")

        if self.schema_version < 1:
            raise ValueError("Schema version must be in positive")

        if not self.aggregate_type or not self.aggregate_type.strip():
            raise ValueError("aggregate_type cannot be empty")

        if self.sequence < 1:
            raise ValueError("Sequence must be positive")

        if not isinstance(self.payload, dict):
            raise ValueError("payload must be a dictionary")

        if self.occurred_at.tzinfo is None:
            raise ValueError("occurred_at must be timezone-aware")

        if (
            self.published_at is not None
            and self.published_at.tzinfo is None
        ):
            raise ValueError("published_at must be timezone-aware")

