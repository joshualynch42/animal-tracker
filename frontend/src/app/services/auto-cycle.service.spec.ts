import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { vi } from 'vitest';
import { environment } from '../../environments/environment';
import { Animal } from '../models/tracking';
import { AutoCycleService } from './auto-cycle.service';
import { TrackerStore } from './tracker.store';

const animals: readonly Animal[] = [
  {
    id: 'whale-001',
    name: 'Blue',
    species: 'Blue whale',
    last_updated: '2026-12-18T12:00:00Z',
    latitude: 30,
    longitude: -120,
    position_file: 'positions/whale-001.json',
    status: 'stale',
    source: 'movebank',
  },
  {
    id: 'turtle-001',
    name: 'Green',
    species: 'Green turtle',
    last_updated: '2019-07-28T18:06:31Z',
    latitude: -6,
    longitude: 72,
    position_file: 'positions/turtle-001.json',
    status: 'historical',
    source: 'movebank_repository',
  },
];

describe('AutoCycleService', () => {
  const selectedAnimalId = signal<string | null>('whale-001');
  let selectAnimal: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.clear();
    selectAnimal = vi.fn(async () => undefined);
    TestBed.configureTestingModule({
      providers: [
        AutoCycleService,
        {
          provide: TrackerStore,
          useValue: {
            visibleAnimals: signal(animals),
            selectedAnimalId,
            selectAnimal,
          },
        },
      ],
    });
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
  });

  it('does not cycle until enabled', async () => {
    const service = TestBed.inject(AutoCycleService);

    await vi.advanceTimersByTimeAsync(
      environment.autoCycleInactivityMs + environment.autoCycleIntervalMs,
    );

    expect(service.enabled()).toBe(false);
    expect(selectAnimal).not.toHaveBeenCalled();
  });

  it('starts after inactivity and pauses on interaction', async () => {
    const service = TestBed.inject(AutoCycleService);
    service.setEnabled(true);

    await vi.advanceTimersByTimeAsync(environment.autoCycleInactivityMs);
    await vi.advanceTimersByTimeAsync(environment.autoCycleIntervalMs);

    expect(selectAnimal).toHaveBeenCalledWith('turtle-001');

    service.notifyInteraction();
    selectAnimal.mockClear();
    await vi.advanceTimersByTimeAsync(environment.autoCycleIntervalMs);
    expect(selectAnimal).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(environment.autoCycleInactivityMs);
    await vi.advanceTimersByTimeAsync(environment.autoCycleIntervalMs);
    expect(selectAnimal).toHaveBeenCalled();
  });

  it('persists the enabled setting', () => {
    const service = TestBed.inject(AutoCycleService);
    service.setEnabled(true);

    expect(localStorage.getItem('animal-tracker:auto-cycle-enabled')).toBe('true');
  });
});
