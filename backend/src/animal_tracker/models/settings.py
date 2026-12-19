from typing import Literal

from pydantic import BaseModel, Field, model_validator


class StatusThresholds(BaseModel):
    recent_days: int = Field(default=3, ge=1)
    stale_days: int = Field(default=30, ge=1)

    @model_validator(mode="after")
    def validate_order(self) -> "StatusThresholds":
        if self.recent_days >= self.stale_days:
            raise ValueError("recent_days must be less than stale_days")
        return self


class AnimalConfig(BaseModel):
    id: str = Field(min_length=1)
    display_name: str = Field(min_length=1)
    species: str = Field(min_length=1)
    source: Literal["movebank", "movebank_repository"]
    study_id: int | None = None
    individual_id: int | None = None
    csv_url: str | None = None
    individual_local_identifier: str | None = None
    image_url: str | None = None
    image_credit: str | None = None
    diet: str | None = None
    native_range: str | None = None
    fun_fact: str | None = None
    thresholds: StatusThresholds | None = None
    force_historical: bool = False
    max_points: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_source_config(self) -> "AnimalConfig":
        if self.source == "movebank":
            if self.study_id is None or self.individual_id is None:
                raise ValueError("Movebank animals require study_id and individual_id")
        elif self.csv_url is None or self.individual_local_identifier is None:
            raise ValueError(
                "Movebank repository animals require csv_url and individual_local_identifier"
            )
        return self


class AnimalsSettings(BaseModel):
    animals: list[AnimalConfig]
    thresholds: StatusThresholds = Field(default_factory=StatusThresholds)

    @model_validator(mode="after")
    def validate_settings(self) -> "AnimalsSettings":
        ids = [animal.id for animal in self.animals]
        if len(ids) != len(set(ids)):
            raise ValueError("Animal ids must be unique")
        for animal in self.animals:
            if animal.thresholds is None:
                animal.thresholds = self.thresholds.model_copy(deep=True)
        return self
