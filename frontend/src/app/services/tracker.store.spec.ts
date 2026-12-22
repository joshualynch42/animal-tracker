import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { environment } from '../../environments/environment';
import { Animal, Position } from '../models/tracking';
import { AnimalDataService } from './animal-data.service';
import { TrackerStore } from './tracker.store';

const whale: Animal = {
  id: 'whale-001',
  name: 'Blue',
  species: 'Blue whale',
  last_updated: '2026-12-18T12:00:00Z',
  latitude: 30,
  longitude: -120,
  position_file: 'positions/whale-001.json',
  status: 'stale',
  source: 'movebank',
};

const turtle: Animal = {
  id: 'turtle-001',
  name: 'Green',
  species: 'Green turtle',
  last_updated: '2019-07-28T18:06:31Z',
  latitude: -6,
  longitude: 72,
  position_file: 'positions/turtle-001.json',
  status: 'historical',
  source: 'movebank_repository',
};

const whalePositions: readonly Position[] = [{
  timestamp: '2026-12-18T12:00:00Z',
  latitude: 30,
  longitude: -120,
}];

describe('TrackerStore', () => {
  let animals: readonly Animal[];
  let selectedPositions: readonly Position[];
  let dataService: {
    loadAnimals: ReturnType<typeof vi.fn>;
    loadPositions: ReturnType<typeof vi.fn>;
  };

  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.clear();
    animals = [turtle, whale];
    selectedPositions = whalePositions;
    dataService = {
      loadAnimals: vi.fn(() => of({ ok: true, data: animals })),
      loadPositions: vi.fn(() => of({ ok: true, data: selectedPositions })),
    };
    TestBed.configureTestingModule({
      providers: [
        TrackerStore,
        { provide: AnimalDataService, useValue: dataService },
      ],
    });
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
  });

  it('selects the most recent non-historical animal by default', async () => {
    const store = TestBed.inject(TrackerStore);
    await store.refresh();

    expect(store.selectedAnimalId()).toBe('whale-001');
    expect(store.animals()).toEqual(animals);
    expect(store.positions()).toEqual(whalePositions);
  });

  it('retains the selected animal and last good data across refresh failures', async () => {
    const store = TestBed.inject(TrackerStore);
    await store.refresh();
    await store.selectAnimal('whale-001');

    const previousRefreshed = store.lastRefreshed();
    dataService.loadPositions.mockReturnValue(of({
      ok: false,
      error: { kind: 'http', message: 'Offline' },
    }));
    await store.refresh();

    expect(store.selectedAnimalId()).toBe('whale-001');
    expect(store.positions()).toEqual(whalePositions);
    expect(store.lastRefreshed()).toBe(previousRefreshed);
    expect(store.isOffline()).toBe(true);
  });

  it('updates lastRefreshed only after a complete successful refresh', async () => {
    const store = TestBed.inject(TrackerStore);
    await store.refresh();
    const successfulRefresh = store.lastRefreshed();

    expect(successfulRefresh).not.toBeNull();

    dataService.loadAnimals.mockReturnValue(of({
      ok: false,
      error: { kind: 'http', message: 'Offline' },
    }));
    await store.refresh();

    expect(store.lastRefreshed()).toBe(successfulRefresh);
  });

  it('refreshes periodically on the configured interval', async () => {
    const store = TestBed.inject(TrackerStore);
    await store.refresh();
    dataService.loadAnimals.mockClear();
    dataService.loadPositions.mockClear();

    await vi.advanceTimersByTimeAsync(environment.refreshIntervalMs);

    expect(dataService.loadAnimals).toHaveBeenCalled();
    expect(store.selectedAnimalId()).toBe('whale-001');
  });

  it('sorts animals by latest update, newest first', async () => {
    const store = TestBed.inject(TrackerStore);
    await store.refresh();

    expect(store.sortedAnimals().map((animal) => animal.id)).toEqual(['whale-001', 'turtle-001']);
  });

  it('cycles only through visible animals and keeps at least one visible', async () => {
    const store = TestBed.inject(TrackerStore);
    await store.refresh();

    store.setAnimalVisible('whale-001', false);
    expect(store.visibleAnimals().map((animal) => animal.id)).toEqual(['whale-001']);

    store.setTrackingMode('historical');
    expect(store.visibleAnimals().map((animal) => animal.id)).toEqual(['turtle-001']);
    expect(store.selectedAnimalId()).toBe('turtle-001');

    store.setAnimalVisible('turtle-001', false);
    expect(store.visibleAnimals().map((animal) => animal.id)).toEqual(['turtle-001']);
  });

  it('shows only live animals in live mode and only historical ones after switching', async () => {
    const store = TestBed.inject(TrackerStore);
    await store.refresh();

    expect(store.trackingMode()).toBe('live');
    expect(store.modeAnimals().map((animal) => animal.id)).toEqual(['whale-001']);

    store.setTrackingMode('historical');

    expect(store.modeAnimals().map((animal) => animal.id)).toEqual(['turtle-001']);
    expect(store.selectedAnimalId()).toBe('turtle-001');
  });

  it('keeps hidden state per animal across mode switches', async () => {
    animals = [turtle, whale, { ...turtle, id: 'turtle-002', name: 'Other' }];
    const store = TestBed.inject(TrackerStore);
    await store.refresh();

    store.setTrackingMode('historical');
    store.setAnimalVisible('turtle-001', false);
    store.setTrackingMode('live');
    store.setTrackingMode('historical');

    expect(store.visibleAnimals().map((animal) => animal.id)).toEqual(['turtle-002']);
  });
});
