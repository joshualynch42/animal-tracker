import { HttpClient, HttpErrorResponse, HttpHeaders } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { catchError, map, Observable, of } from 'rxjs';
import { environment } from '../../environments/environment';
import { DataResult } from '../models/data-result';
import { Animal, Position } from '../models/tracking';

@Injectable({ providedIn: 'root' })
export class AnimalDataService {
  private readonly http = inject(HttpClient);

  loadAnimals(): Observable<DataResult<readonly Animal[]>> {
    return this.loadJson<readonly Animal[]>('animals.json', isAnimalArray);
  }

  loadPositions(positionFile: string): Observable<DataResult<readonly Position[]>> {
    return this.loadJson<readonly Position[]>(positionFile, isPositionArray);
  }

  private loadJson<T>(
    relativePath: string,
    validator: (value: unknown) => value is T,
  ): Observable<DataResult<T>> {
    const baseUrl = environment.dataBaseUrl.replace(/\/$/, '');
    const separator = relativePath.includes('?') ? '&' : '?';
    const url = `${baseUrl}/${relativePath}${separator}_=${Date.now()}`;
    const headers = new HttpHeaders({
      'Cache-Control': 'no-cache',
      'Pragma': 'no-cache',
    });

    return this.http.get<unknown>(url, { headers }).pipe(
      map((value): DataResult<T> => {
        if (validator(value)) {
          return { ok: true, data: value };
        }
        return {
          ok: false,
          error: {
            kind: 'malformed',
            message: `Malformed data returned by ${relativePath}`,
          },
        };
      }),
      catchError((error: unknown) => of(toDataError(error))),
    );
  }
}

function toDataError(error: unknown): DataResult<never> {
  if (error instanceof HttpErrorResponse) {
    if (error.status === 404) {
      return {
        ok: false,
        error: {
          kind: 'not-found',
          message: 'The requested tracking data was not found.',
          status: error.status,
        },
      };
    }

    if (error.error instanceof SyntaxError) {
      return {
        ok: false,
        error: {
          kind: 'malformed',
          message: 'The tracking data was not valid JSON.',
          status: error.status,
        },
      };
    }

    return {
      ok: false,
      error: {
        kind: error.status === 0 ? 'http' : 'http',
        message: error.message || 'Tracking data could not be loaded.',
        status: error.status,
      },
    };
  }

  return {
    ok: false,
    error: {
      kind: 'malformed',
      message: 'The tracking data response was malformed.',
    },
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function isTrackingStatus(value: unknown): value is Animal['status'] {
  return value === 'recent' || value === 'stale' || value === 'historical';
}

function isAnimal(value: unknown): value is Animal {
  if (!isRecord(value)) {
    return false;
  }

  return typeof value['id'] === 'string'
    && typeof value['name'] === 'string'
    && typeof value['species'] === 'string'
    && typeof value['last_updated'] === 'string'
    && typeof value['latitude'] === 'number'
    && typeof value['longitude'] === 'number'
    && typeof value['position_file'] === 'string'
    && isTrackingStatus(value['status'])
    && typeof value['source'] === 'string';
}

function isAnimalArray(value: unknown): value is readonly Animal[] {
  return Array.isArray(value) && value.every(isAnimal);
}

function isPosition(value: unknown): value is Position {
  if (!isRecord(value)) {
    return false;
  }

  return typeof value['timestamp'] === 'string'
    && typeof value['latitude'] === 'number'
    && typeof value['longitude'] === 'number';
}

function isPositionArray(value: unknown): value is readonly Position[] {
  return Array.isArray(value) && value.every(isPosition);
}
