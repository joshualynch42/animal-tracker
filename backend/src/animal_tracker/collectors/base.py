from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from animal_tracker.models.settings import AnimalConfig
from animal_tracker.models.tracking import Position


class CollectorError(Exception):
    pass


class CollectorAuthError(CollectorError):
    pass


class CollectorHttpError(CollectorError):
    pass


class CollectorParseError(CollectorError):
    pass


class Collector(ABC):
    @abstractmethod
    def fetch(self, animal_config: AnimalConfig, since: datetime | None = None) -> list[Position]:
        raise NotImplementedError


CollectorFactory = type[Collector]
CollectorRegistryEntry = tuple[str, Any]
