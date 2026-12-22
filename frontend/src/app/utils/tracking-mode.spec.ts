import { Animal } from '../models/tracking';
import { animalsInMode, isLiveAnimal } from './tracking-mode';

const now = new Date('2026-12-20T12:00:00Z');

function animalUpdatedAt(lastUpdated: string): Animal {
  return {
    id: lastUpdated,
    name: 'Test',
    species: 'Test species',
    last_updated: lastUpdated,
    latitude: 0,
    longitude: 0,
    position_file: 'positions/test.json',
    status: 'stale',
    source: 'movebank',
  };
}

describe('tracking mode', () => {
  it('treats a data point within the last two months as live', () => {
    expect(isLiveAnimal(animalUpdatedAt('2026-10-21T00:00:00Z'), now)).toBe(true);
  });

  it('treats a data point older than two months as historical', () => {
    expect(isLiveAnimal(animalUpdatedAt('2026-10-19T00:00:00Z'), now)).toBe(false);
  });

  it('splits animals into live and historical lists', () => {
    const recent = animalUpdatedAt('2026-12-12T00:00:00Z');
    const old = animalUpdatedAt('2024-09-28T00:00:00Z');

    expect(animalsInMode([recent, old], 'live', now)).toEqual([recent]);
    expect(animalsInMode([recent, old], 'historical', now)).toEqual([old]);
  });
});
