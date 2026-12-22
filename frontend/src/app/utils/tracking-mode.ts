import { Animal, TrackingMode } from '../models/tracking';

const LIVE_WINDOW_MONTHS = 2;

export function isLiveAnimal(animal: Animal, now: Date): boolean {
  const cutoff = new Date(now);
  cutoff.setMonth(cutoff.getMonth() - LIVE_WINDOW_MONTHS);
  return new Date(animal.last_updated).getTime() >= cutoff.getTime();
}

export function animalsInMode(
  animals: readonly Animal[],
  mode: TrackingMode,
  now: Date,
): Animal[] {
  return animals.filter((animal) => isLiveAnimal(animal, now) === (mode === 'live'));
}
