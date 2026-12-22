from pydantic import BaseModel, Field, model_validator


class StatusThresholds(BaseModel):
    recent_days: int = Field(default=3, ge=1)
    stale_days: int = Field(default=30, ge=1)

    @model_validator(mode="after")
    def validate_order(self) -> "StatusThresholds":
        if self.recent_days >= self.stale_days:
            raise ValueError("recent_days must be less than stale_days")
        return self
