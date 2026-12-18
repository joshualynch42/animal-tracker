from animal_tracker.collectors.base import Collector
from animal_tracker.collectors.movebank import MovebankCollector
from animal_tracker.collectors.movebank_repository import MovebankRepositoryCollector


class CollectorRegistry:
    def __init__(self) -> None:
        self._collectors: dict[str, type[Collector]] = {}

    def register(self, source: str, collector_type: type[Collector]) -> None:
        self._collectors[source] = collector_type

    def get(self, source: str) -> Collector:
        try:
            collector_type = self._collectors[source]
        except KeyError as exc:
            raise KeyError(f"No collector registered for source: {source}") from exc
        return collector_type()


def default_collector_registry() -> CollectorRegistry:
    registry = CollectorRegistry()
    registry.register("movebank", MovebankCollector)
    registry.register("movebank_repository", MovebankRepositoryCollector)
    return registry
