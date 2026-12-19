from datetime import datetime, timezone
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, model_validator


class TrackingStatus(str, Enum):
    RECENT = "recent"
    STALE = "stale"
    HISTORICAL = "historical"


Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class Position(BaseModel):
    timestamp: datetime
    latitude: Latitude
    longitude: Longitude

    def model_post_init(self, __context: object) -> None:
        if self.timestamp.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        self.timestamp = self.timestamp.astimezone(timezone.utc)


class Animal(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    species: str = Field(min_length=1)
    image_url: str | None = None
    last_updated: datetime
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    position_file: str = Field(min_length=1)
    status: TrackingStatus
    source: str = Field(min_length=1)
    distance_km: float | None = Field(default=None, ge=0)
    image_credit: str | None = None
    diet: str | None = None
    native_range: str | None = None
    fun_fact: str | None = None
    fetched_at: datetime

    @model_validator(mode="before")
    @classmethod
    def require_utc(cls, values: object) -> object:
        if isinstance(values, dict):
            for field_name in ("last_updated", "fetched_at"):
                value = values.get(field_name)
                if isinstance(value, datetime) and value.tzinfo is None:
                    raise ValueError(f"{field_name} must be timezone-aware")
        return values

    @model_validator(mode="after")
    def normalize_utc(self) -> "Animal":
        self.last_updated = self.last_updated.astimezone(timezone.utc)
        self.fetched_at = self.fetched_at.astimezone(timezone.utc)
        return self
