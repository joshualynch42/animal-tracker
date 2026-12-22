export type TrackingStatus = 'recent' | 'stale' | 'historical';

export type TrackingMode = 'live' | 'historical';

export interface Animal {
  readonly id: string;
  readonly name: string;
  readonly species: string;
  readonly image_url?: string;
  readonly last_updated: string;
  readonly latitude: number;
  readonly longitude: number;
  readonly position_file: string;
  readonly status: TrackingStatus;
  readonly source: string;
  readonly distance_km?: number;
  readonly image_credit?: string;
  readonly fetched_at?: string;
  readonly diet?: string;
  readonly native_range?: string;
  readonly fun_fact?: string;
}

export interface AnimalVisibilityChange {
  readonly animalId: string;
  readonly visible: boolean;
}

export interface Position {
  readonly timestamp: string;
  readonly latitude: number;
  readonly longitude: number;
}
