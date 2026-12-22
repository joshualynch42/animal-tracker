import { ComponentFixture, TestBed } from '@angular/core/testing';
import { vi } from 'vitest';
import { MapComponent } from './map.component';
import { Position } from '../models/tracking';

const mapMock = vi.hoisted(() => {
  const maps: {
    fitBounds: ReturnType<typeof vi.fn>;
    flyTo: ReturnType<typeof vi.fn>;
    once: ReturnType<typeof vi.fn>;
    remove: ReturnType<typeof vi.fn>;
    canvasContainer: HTMLDivElement;
  }[] = [];

  class Map {
    readonly canvasContainer = document.createElement('div');
    readonly fitBounds = vi.fn();
    readonly flyTo = vi.fn();
    readonly jumpTo = vi.fn();
    readonly resize = vi.fn();
    readonly on = vi.fn();
    readonly setMinZoom = vi.fn();
    readonly getContainer = vi.fn(() => document.createElement('div'));
    readonly once = vi.fn((event: string, callback: () => void) => {
      if (event === 'style.load') {
        callback();
      }
    });
    readonly addControl = vi.fn();
    readonly remove = vi.fn();
    readonly project = vi.fn(([longitude, latitude]: [number, number]) => ({
      x: longitude,
      y: latitude,
    }));
    readonly getCenter = vi.fn(() => ({ lng: 180, lat: 30 }));
    readonly getCanvasContainer = vi.fn(() => this.canvasContainer);

    constructor() {
      maps.push(this);
    }
  }

  class Marker {
    readonly setLngLat = vi.fn(() => this);
    readonly addTo = vi.fn(() => this);
    readonly remove = vi.fn();
    readonly getMap = vi.fn(() => null);
  }

  class NavigationControl {
  }

  return { maps, Map, Marker, NavigationControl };
});

vi.mock('maplibre-gl', () => ({
  Map: mapMock.Map,
  Marker: mapMock.Marker,
  NavigationControl: mapMock.NavigationControl,
  LngLatBounds: class {
    readonly extend = vi.fn(() => this);
    readonly getSouthWest = vi.fn(() => ({ lng: -170, lat: 20 }));
    readonly getNorthEast = vi.fn(() => ({ lng: 170, lat: 40 }));
  },
}));

describe('MapComponent', () => {
  let fixture: ComponentFixture<MapComponent>;

  function getTrailSegments(container: HTMLElement): Element[] {
    return Array.from(container.querySelectorAll('.trail-overlay line'));
  }

  beforeEach(async () => {
    mapMock.maps.length = 0;
    Object.defineProperty(window, 'WebGL2RenderingContext', {
      configurable: true,
      value: class {},
    });
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(
      {} as CanvasRenderingContext2D,
    );

    await TestBed.configureTestingModule({
      imports: [MapComponent],
    }).compileComponents();
    fixture = TestBed.createComponent(MapComponent);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('creates one map and redraws the trail segments without recreating it', () => {
    const positions: readonly Position[] = [
      { timestamp: '2026-12-18T10:00:00Z', latitude: 30, longitude: 170 },
      { timestamp: '2026-12-18T11:00:00Z', latitude: 31, longitude: -170 },
    ];

    fixture.componentRef.setInput('positions', positions);
    fixture.componentRef.setInput('latestPosition', positions[1]);
    fixture.componentRef.setInput('status', 'recent');
    fixture.componentRef.setInput('animalId', 'whale-001');
    fixture.detectChanges();

    expect(mapMock.maps).toHaveLength(1);

    fixture.componentRef.setInput('positions', [
      ...positions,
      { timestamp: '2026-12-18T12:00:00Z', latitude: 32, longitude: -169 },
    ]);
    fixture.componentRef.setInput('latestPosition', {
      timestamp: '2026-12-18T12:00:00Z',
      latitude: 32,
      longitude: -169,
    });
    fixture.detectChanges();

    expect(mapMock.maps).toHaveLength(1);
    const nodeTitles = Array.from(
      mapMock.maps[0].canvasContainer.querySelectorAll('.trail-node title'),
      (title) => title.textContent,
    );
    expect(nodeTitles).toHaveLength(3);
    expect(nodeTitles.every((title) => title && title !== 'Unknown')).toBe(true);
    expect(getTrailSegments(mapMock.maps[0].canvasContainer)).toHaveLength(2);
  });

  it('hides trail points on the far side of the globe', () => {
    const positions: readonly Position[] = [
      { timestamp: '2026-12-18T10:00:00Z', latitude: -30, longitude: 0 },
      { timestamp: '2026-12-18T11:00:00Z', latitude: 30, longitude: 170 },
    ];

    fixture.componentRef.setInput('positions', positions);
    fixture.componentRef.setInput('latestPosition', positions[1]);
    fixture.detectChanges();

    const container = mapMock.maps[0].canvasContainer;
    expect(container.querySelectorAll('.trail-node')).toHaveLength(1);
    expect(getTrailSegments(container)).toHaveLength(0);
  });

  it('focuses only when positions for a newly selected animal arrive', () => {
    const firstAnimal: readonly Position[] = [
      { timestamp: '2026-12-18T10:00:00Z', latitude: 30, longitude: 10 },
      { timestamp: '2026-12-18T11:00:00Z', latitude: 31, longitude: 11 },
    ];
    const secondAnimal: readonly Position[] = [
      { timestamp: '2026-12-18T10:00:00Z', latitude: -20, longitude: 150 },
      { timestamp: '2026-12-18T11:00:00Z', latitude: -21, longitude: 151 },
    ];

    fixture.componentRef.setInput('positions', firstAnimal);
    fixture.componentRef.setInput('latestPosition', firstAnimal[1]);
    fixture.componentRef.setInput('animalId', 'arvin');
    fixture.detectChanges();

    const map = mapMock.maps[0];
    expect(map.fitBounds).toHaveBeenCalledTimes(1);

    fixture.componentRef.setInput('animalId', 'whale-001');
    fixture.detectChanges();
    expect(map.fitBounds).toHaveBeenCalledTimes(1);

    fixture.componentRef.setInput('positions', secondAnimal);
    fixture.componentRef.setInput('latestPosition', secondAnimal[1]);
    fixture.detectChanges();
    expect(map.fitBounds).toHaveBeenCalledTimes(2);

    fixture.componentRef.setInput('positions', [
      ...secondAnimal,
      { timestamp: '2026-12-18T12:00:00Z', latitude: -22, longitude: 152 },
    ]);
    fixture.detectChanges();
    expect(map.fitBounds).toHaveBeenCalledTimes(2);
  });
});
