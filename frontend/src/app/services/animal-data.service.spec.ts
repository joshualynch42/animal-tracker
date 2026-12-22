import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';
import { AnimalDataService } from './animal-data.service';

describe('AnimalDataService', () => {
  let service: AnimalDataService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(AnimalDataService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('loads animals and positions only when requested', async () => {
    const animals = [{
      id: 'whale-001',
      name: 'Blue',
      species: 'Blue whale',
      last_updated: '2026-12-18T12:00:00Z',
      latitude: 30,
      longitude: -120,
      position_file: 'positions/whale-001.json',
      status: 'stale',
      source: 'movebank',
    }];

    const animalPromise = firstValueFrom(service.loadAnimals());
    const animalRequest = http.expectOne((request) =>
      request.url.includes('data/animals.json'));
    animalRequest.flush(animals);
    await expect(animalPromise).resolves.toEqual({ ok: true, data: animals });

    expect(http.match((request) =>
      request.url.includes('positions/whale-001.json'))).toHaveLength(0);

    const positionPromise = firstValueFrom(
      service.loadPositions('positions/whale-001.json'),
    );
    const positionRequest = http.expectOne((request) =>
      request.url.includes('data/positions/whale-001.json'));
    positionRequest.flush([{
      timestamp: '2026-12-18T12:00:00Z',
      latitude: 30,
      longitude: -120,
    }]);
    await expect(positionPromise).resolves.toEqual({
      ok: true,
      data: [{ timestamp: '2026-12-18T12:00:00Z', latitude: 30, longitude: -120 }],
    });
  });

  it('returns a typed not-found result for a 404', async () => {
    const promise = firstValueFrom(service.loadAnimals());
    const request = http.expectOne((request) =>
      request.url.includes('data/animals.json'));
    request.flush('missing', { status: 404, statusText: 'Not Found' });

    await expect(promise).resolves.toMatchObject({
      ok: false,
      error: { kind: 'not-found', status: 404 },
    });
  });

  it('returns a typed malformed result for malformed JSON', async () => {
    const promise = firstValueFrom(service.loadAnimals());
    const request = http.expectOne((request) =>
      request.url.includes('data/animals.json'));
    request.flush('{not-json', { status: 200, statusText: 'OK' });

    const result = await promise;
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.kind).toBe('malformed');
    }
  });

  it('resolves data URLs against the document base and adds a cache-busting parameter', () => {
    const base = document.createElement('base');
    base.href = '/animal-tracker/';
    document.head.append(base);

    try {
      service.loadAnimals().subscribe();
      const request = http.expectOne((request) =>
        request.url.includes('data/animals.json'));

      const url = new URL(request.request.url);
      expect(url.pathname).toBe('/animal-tracker/data/animals.json');
      expect(url.searchParams.has('_')).toBe(true);
      request.flush([]);
    } finally {
      base.remove();
    }
  });
});
