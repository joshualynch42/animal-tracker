import { Component, computed, inject } from '@angular/core';
import { AnimalVisibilityChange, TrackingMode } from './models/tracking';
import { AnimalInfoPanelComponent } from './information/animal-info-panel.component';
import { MapComponent } from './map/map.component';
import { AnimalSelectorComponent } from './selector/animal-selector.component';
import { StatusBadgeComponent } from './status/status-badge.component';
import { AutoCycleService } from './services/auto-cycle.service';
import { TrackerStore } from './services/tracker.store';

@Component({
  imports: [
    AnimalInfoPanelComponent,
    AnimalSelectorComponent,
    MapComponent,
    StatusBadgeComponent,
  ],
  selector: 'app-root',
  styleUrl: './app.css',
  templateUrl: './app.html',
})
export class App {
  protected readonly title = 'Animal Tracker';
  protected readonly store = inject(TrackerStore);
  protected readonly autoCycle = inject(AutoCycleService);
  protected readonly selectedAnimal = computed(() =>
    this.store.animals().find(
      (animal) => animal.id === this.store.selectedAnimalId(),
    ) ?? null,
  );
  protected readonly latestPosition = computed(() => {
    const positions = this.store.positions();
    return positions.length > 0 ? positions[positions.length - 1] : null;
  });

  selectAnimal(animalId: string): void {
    this.autoCycle.notifyInteraction();
    void this.store.selectAnimal(animalId);
  }

  setAnimalVisible(change: AnimalVisibilityChange): void {
    this.autoCycle.notifyInteraction();
    this.store.setAnimalVisible(change.animalId, change.visible);
  }

  setTrackingMode(mode: TrackingMode): void {
    this.autoCycle.notifyInteraction();
    this.store.setTrackingMode(mode);
  }

  toggleAutoCycle(): void {
    this.autoCycle.setEnabled(!this.autoCycle.enabled());
  }

  notifyInteraction(): void {
    this.autoCycle.notifyInteraction();
  }

  formatRefreshed(): string {
    const refreshed = this.store.lastRefreshed();
    if (!refreshed) {
      return 'Waiting for tracking data';
    }
    return `Refreshed ${formatTimeAgo(refreshed, new Date())}`;
  }
}

function formatTimeAgo(timestamp: Date, now: Date): string {
  const elapsedMinutes = Math.max(
    0,
    Math.floor((now.getTime() - timestamp.getTime()) / (60 * 1000)),
  );
  if (elapsedMinutes < 1) {
    return 'just now';
  }
  if (elapsedMinutes < 60) {
    return `${elapsedMinutes} min ago`;
  }
  return `${Math.floor(elapsedMinutes / 60)} hr ago`;
}
