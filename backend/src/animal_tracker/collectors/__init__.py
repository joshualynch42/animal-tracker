"""Data collectors for tracking providers."""

from animal_tracker.collectors.base import (
    Collector,
    CollectorAuthError,
    CollectorError,
    CollectorHttpError,
    CollectorParseError,
)
from animal_tracker.collectors.movebank import MovebankCollector
from animal_tracker.collectors.movebank_repository import MovebankRepositoryCollector
from animal_tracker.collectors.registry import CollectorRegistry, default_collector_registry

__all__ = [
    "Collector",
    "CollectorAuthError",
    "CollectorError",
    "CollectorHttpError",
    "CollectorParseError",
    "CollectorRegistry",
    "MovebankCollector",
    "MovebankRepositoryCollector",
    "default_collector_registry",
]
