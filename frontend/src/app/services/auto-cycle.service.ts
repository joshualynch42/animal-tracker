import { DestroyRef, Injectable, inject, signal } from '@angular/core';
import { environment } from '../../environments/environment';
import { TrackerStore } from './tracker.store';

const AUTO_CYCLE_STORAGE_KEY = 'animal-tracker:auto-cycle-enabled';

@Injectable({ providedIn: 'root' })
export class AutoCycleService {
  readonly enabled = signal(this.loadEnabled());

  private readonly store = inject(TrackerStore);
  private readonly destroyRef = inject(DestroyRef);
  private cycleTimer: ReturnType<typeof setInterval> | undefined;
  private inactivityTimer: ReturnType<typeof setTimeout> | undefined;

  constructor() {
    if (this.enabled()) {
      this.startAfterInactivity();
    }
    this.destroyRef.onDestroy(() => this.clearTimers());
  }

  setEnabled(enabled: boolean): void {
    this.enabled.set(enabled);
    localStorage.setItem(AUTO_CYCLE_STORAGE_KEY, String(enabled));
    this.clearTimers();
    if (enabled) {
      this.startAfterInactivity();
    }
  }

  notifyInteraction(): void {
    if (!this.enabled()) {
      return;
    }
    this.clearTimers();
    this.startAfterInactivity();
  }

  private loadEnabled(): boolean {
    return localStorage.getItem(AUTO_CYCLE_STORAGE_KEY) === 'true';
  }

  private startAfterInactivity(): void {
    this.inactivityTimer = setTimeout(() => {
      this.startCycling();
    }, environment.autoCycleInactivityMs);
  }

  private startCycling(): void {
    this.cycleTimer = setInterval(() => {
      const animals = this.store.visibleAnimals();
      if (animals.length < 2) {
        return;
      }
      const currentId = this.store.selectedAnimalId();
      const currentIndex = animals.findIndex((animal) => animal.id === currentId);
      const nextIndex = currentIndex >= 0 ? (currentIndex + 1) % animals.length : 0;
      void this.store.selectAnimal(animals[nextIndex].id);
    }, environment.autoCycleIntervalMs);
  }

  private clearTimers(): void {
    if (this.cycleTimer) {
      clearInterval(this.cycleTimer);
      this.cycleTimer = undefined;
    }
    if (this.inactivityTimer) {
      clearTimeout(this.inactivityTimer);
      this.inactivityTimer = undefined;
    }
  }
}
