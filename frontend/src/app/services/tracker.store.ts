import { Injectable, DestroyRef, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../environments/environment';
import { Animal, Position, TrackingMode } from '../models/tracking';
import { animalsInMode } from '../utils/tracking-mode';
import { AnimalDataService } from './animal-data.service';

const HIDDEN_ANIMALS_STORAGE_KEY = 'animal-tracker:hidden-animal-ids';

@Injectable({ providedIn: 'root' })
export class TrackerStore {
  readonly animals = signal<readonly Animal[]>([]);
  readonly hiddenAnimalIds = signal<readonly string[]>(this.loadHiddenAnimalIds());
  readonly trackingMode = signal<TrackingMode>('live');
  readonly selectedAnimalId = signal<string | null>(null);
  readonly positions = signal<readonly Position[]>([]);
  readonly lastRefreshed = signal<Date | null>(null);
  readonly isOffline = signal(false);
  readonly error = signal<string | null>(null);
  readonly sortedAnimals = computed(() => sortByLatestUpdate(this.animals()));
  readonly modeAnimals = computed(() =>
    animalsInMode(this.sortedAnimals(), this.trackingMode(), this.referenceTime()),
  );
  readonly visibleAnimals = computed(() => {
    const hidden = new Set(this.hiddenAnimalIds());
    return this.modeAnimals().filter((animal) => !hidden.has(animal.id));
  });

  private readonly dataService = inject(AnimalDataService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly referenceTime = signal(new Date());
  private refreshTimer: ReturnType<typeof setInterval> | undefined;

  constructor() {
    this.startPeriodicRefresh();
    this.listenForConnectivity();
    void this.refresh();
  }

  async refresh(): Promise<void> {
    this.referenceTime.set(new Date());
    const animalsResult = await firstValueFrom(this.dataService.loadAnimals());
    if (!animalsResult.ok) {
      this.isOffline.set(true);
      this.error.set(animalsResult.error.message);
      return;
    }

    this.animals.set(animalsResult.data);
    const selectedId = this.resolveSelection(this.visibleAnimals());
    this.selectedAnimalId.set(selectedId);

    if (!selectedId) {
      this.positions.set([]);
      this.lastRefreshed.set(new Date());
      this.isOffline.set(false);
      this.error.set(null);
      return;
    }

    const animal = animalsResult.data.find((item) => item.id === selectedId);
    if (!animal) {
      this.isOffline.set(true);
      this.error.set('The selected animal is no longer available.');
      return;
    }

    const positionsResult = await firstValueFrom(
      this.dataService.loadPositions(animal.position_file),
    );
    if (!positionsResult.ok) {
      this.isOffline.set(true);
      this.error.set(positionsResult.error.message);
      return;
    }

    this.positions.set(positionsResult.data);
    this.lastRefreshed.set(new Date());
    this.isOffline.set(false);
    this.error.set(null);
  }

  async selectAnimal(animalId: string): Promise<void> {
    const animal = this.animals().find((item) => item.id === animalId);
    if (!animal) {
      return;
    }

    this.selectedAnimalId.set(animalId);
    const positionsResult = await firstValueFrom(
      this.dataService.loadPositions(animal.position_file),
    );
    if (!positionsResult.ok) {
      this.isOffline.set(true);
      this.error.set(positionsResult.error.message);
      return;
    }

    this.positions.set(positionsResult.data);
    this.isOffline.set(false);
    this.error.set(null);
  }

  setAnimalVisible(animalId: string, visible: boolean): void {
    const hidden = new Set(this.hiddenAnimalIds());
    if (visible) {
      hidden.delete(animalId);
    } else {
      hidden.add(animalId);
    }

    const remaining = this.modeAnimals().filter((animal) => !hidden.has(animal.id));
    if (remaining.length === 0) {
      return;
    }

    this.hiddenAnimalIds.set([...hidden]);
    localStorage.setItem(HIDDEN_ANIMALS_STORAGE_KEY, JSON.stringify([...hidden]));

    const selectedId = this.selectedAnimalId();
    if (!this.visibleAnimals().some((animal) => animal.id === selectedId)) {
      this.selectFirstVisible();
    }
  }

  setTrackingMode(mode: TrackingMode): void {
    if (mode === this.trackingMode()) {
      return;
    }
    this.trackingMode.set(mode);

    const selectedId = this.selectedAnimalId();
    if (!this.visibleAnimals().some((animal) => animal.id === selectedId)) {
      this.selectFirstVisible();
    }
  }

  private selectFirstVisible(): void {
    const first = this.visibleAnimals()[0];
    if (first) {
      void this.selectAnimal(first.id);
      return;
    }
    this.selectedAnimalId.set(null);
    this.positions.set([]);
  }

  private resolveSelection(visibleAnimals: readonly Animal[]): string | null {
    const currentId = this.selectedAnimalId();
    if (currentId && visibleAnimals.some((animal) => animal.id === currentId)) {
      return currentId;
    }
    return this.resolveDefaultAnimal(visibleAnimals);
  }

  private resolveDefaultAnimal(visibleAnimals: readonly Animal[]): string | null {
    if (visibleAnimals.length === 0) {
      return null;
    }

    const configuredId = environment.featuredAnimalId;
    if (configuredId && visibleAnimals.some((animal) => animal.id === configuredId)) {
      return configuredId;
    }

    return visibleAnimals[0].id;
  }

  private loadHiddenAnimalIds(): string[] {
    const stored = localStorage.getItem(HIDDEN_ANIMALS_STORAGE_KEY);
    if (!stored) {
      return [];
    }
    try {
      const parsed: unknown = JSON.parse(stored);
      return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === 'string') : [];
    } catch {
      return [];
    }
  }

  private startPeriodicRefresh(): void {
    this.refreshTimer = setInterval(() => {
      void this.refresh();
    }, environment.refreshIntervalMs);
    this.destroyRef.onDestroy(() => {
      if (this.refreshTimer) {
        clearInterval(this.refreshTimer);
      }
    });
  }

  private listenForConnectivity(): void {
    const handleOffline = (): void => this.isOffline.set(true);
    const handleOnline = (): void => {
      this.isOffline.set(false);
      void this.refresh();
    };
    window.addEventListener('offline', handleOffline);
    window.addEventListener('online', handleOnline);
    this.destroyRef.onDestroy(() => {
      window.removeEventListener('offline', handleOffline);
      window.removeEventListener('online', handleOnline);
    });
  }
}

function sortByLatestUpdate(animals: readonly Animal[]): Animal[] {
  return [...animals].sort((left, right) => right.last_updated.localeCompare(left.last_updated));
}
