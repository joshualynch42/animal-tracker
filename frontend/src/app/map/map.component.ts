import {
  AfterViewInit,
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  effect,
  inject,
  input,
  viewChild,
} from '@angular/core';
import { Map, Marker, NavigationControl } from 'maplibre-gl';
import { MAP_FOCUS, MAP_INITIAL_VIEW, MAP_STYLE, MAP_TRAIL, MAP_WORLD_TILE_SIZE } from './map-style.config';
import { Position, TrackingStatus } from '../models/tracking';
import { formatTimestamp } from '../utils/format-timestamp';

type Coordinate = [number, number];

interface TrailPoint {
  readonly coordinate: Coordinate;
  readonly timestamp: string;
}

interface ScreenPoint {
  readonly x: number;
  readonly y: number;
}

const SVG_NAMESPACE = 'http://www.w3.org/2000/svg';
const IS_GLOBE = MAP_STYLE.projection?.type === 'globe';

@Component({
  selector: 'app-map',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="map" [attr.aria-label]="mapLabel()" #mapContainer></div>`,
  styles: `
    :host {
      display: block;
      min-height: 0;
      height: 100%;
    }

    .map {
      width: 100%;
      height: 100%;
      min-height: 18rem;
      background: var(--color-ocean-deep);
    }

    :host ::ng-deep .trail-overlay {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      pointer-events: none;
    }

    :host ::ng-deep .trail-node {
      pointer-events: auto;
    }

    :host ::ng-deep .animal-marker {
      --marker-color: var(--color-historical);
      width: 1.25rem;
      height: 1.25rem;
      border: 3px solid var(--color-text);
      border-radius: 50%;
      background: var(--marker-color);
    }

    :host ::ng-deep .animal-marker::after {
      content: '';
      position: absolute;
      inset: -3px;
      border-radius: 50%;
      background: var(--marker-color);
      opacity: 0;
    }

    :host ::ng-deep .animal-marker[data-status='recent'] {
      --marker-color: var(--color-recent);
    }

    :host ::ng-deep .animal-marker[data-status='recent']::after {
      animation: animal-marker-pulse 2.4s ease-out infinite;
    }

    :host ::ng-deep .animal-marker[data-status='stale'] {
      --marker-color: var(--color-stale);
    }

    @keyframes animal-marker-pulse {
      0% {
        transform: scale(1);
        opacity: 0.6;
      }
      100% {
        transform: scale(3);
        opacity: 0;
      }
    }
  `,
})
export class MapComponent implements AfterViewInit {
  readonly positions = input<readonly Position[]>([]);
  readonly latestPosition = input<Position | null>(null);
  readonly status = input<TrackingStatus>('historical');
  readonly animalId = input<string | null>(null);
  readonly mapLabel = input('Animal tracking map');

  private readonly mapContainer = viewChild.required<ElementRef<HTMLDivElement>>('mapContainer');
  private readonly destroyRef = inject(DestroyRef);
  private readonly markerElement = createMarkerElement();
  private readonly marker = new Marker({ element: this.markerElement });
  private map: Map | null = null;
  private mapLoaded = false;
  private markerAttached = false;
  private trailPoints: readonly TrailPoint[] = [];
  private trailOverlay: SVGSVGElement | null = null;
  private focusedPositions: readonly Position[] | null = null;
  private focusedAnimalId: string | null | undefined;
  private hasFocused = false;

  constructor() {
    effect(() => this.syncMap());
    this.destroyRef.onDestroy(() => this.removeMap());
  }

  ngAfterViewInit(): void {
    if (!supportsWebGl()) {
      return;
    }

    const map = new Map({
      container: this.mapContainer().nativeElement,
      style: MAP_STYLE,
      center: MAP_INITIAL_VIEW.center,
      zoom: MAP_INITIAL_VIEW.zoom,
      attributionControl: { compact: false },
    });
    this.map = map;
    map.addControl(new NavigationControl({ showCompass: false }), 'bottom-right');
    map.once('style.load', () => this.onStyleLoad(map));
  }

  private onStyleLoad(map: Map): void {
    this.trailOverlay = createTrailOverlay();
    map.getCanvasContainer().appendChild(this.trailOverlay);
    map.on('move', () => this.renderTrail());
    map.on('resize', () => {
      this.updateMinZoom(map);
      this.renderTrail();
    });
    this.updateMinZoom(map);
    this.mapLoaded = true;
    this.syncMap();
  }

  private updateMinZoom(map: Map): void {
    const width = map.getContainer().clientWidth;
    if (width > 0) {
      map.setMinZoom(Math.log2(width / MAP_WORLD_TILE_SIZE));
    }
  }

  private syncMap(): void {
    const positions = this.positions();
    const latest = this.latestPosition();
    const status = this.status();
    const animalId = this.animalId();

    if (!this.map || !this.mapLoaded) {
      return;
    }

    const trailPoints = toTrailPoints(positions);
    this.updateTrail(trailPoints);
    this.updateMarker(latest, status);
    this.focusOnNewAnimal(positions, trailPoints.map((point) => point.coordinate), animalId);
  }

  private updateTrail(trailPoints: readonly TrailPoint[]): void {
    this.trailPoints = trailPoints;
    this.renderTrail();
  }

  private renderTrail(): void {
    const map = this.map;
    const overlay = this.trailOverlay;
    if (!map || !overlay) {
      return;
    }

    const center = map.getCenter();
    const count = this.trailPoints.length;
    const points = this.trailPoints.map((point, index) => ({
      screen: map.project(point.coordinate),
      timestamp: point.timestamp,
      color: trailColorAt(trailProgress(index, count)),
      visible: !IS_GLOBE || isOnNearHemisphere(point.coordinate, [center.lng, center.lat]),
    }));
    const segments = points.slice(1).flatMap((to, index) => {
      const from = points[index];
      if (!from.visible || !to.visible) {
        return [];
      }
      return [
        createTrailSegment(from.screen, to.screen, trailColorAt(trailProgress(index + 1, count))),
      ];
    });
    const nodes = points
      .filter((point) => point.visible)
      .map((point) => createTrailNode(point.screen, point.timestamp, point.color));
    overlay.replaceChildren(...segments, ...nodes);
  }

  private updateMarker(latest: Position | null, status: TrackingStatus): void {
    if (!this.map) {
      return;
    }

    this.markerElement.dataset['status'] = status;
    if (!latest) {
      this.marker.remove();
      this.markerAttached = false;
      return;
    }

    this.markerElement.title = formatTimestamp(latest.timestamp);
    this.marker.setLngLat([latest.longitude, latest.latitude]);
    if (!this.markerAttached) {
      this.marker.addTo(this.map);
      this.markerAttached = true;
    }
  }

  private focusOnNewAnimal(
    positions: readonly Position[],
    coordinates: readonly Coordinate[],
    animalId: string | null,
  ): void {
    const hasNewPositions = positions !== this.focusedPositions;
    const hasNewAnimal = animalId !== this.focusedAnimalId;
    if (!this.map || positions.length === 0 || !hasNewPositions || !hasNewAnimal) {
      return;
    }

    this.focusedPositions = positions;
    this.focusedAnimalId = animalId;
    const duration = this.hasFocused ? MAP_FOCUS.durationMs : 0;
    this.hasFocused = true;

    const focusCoordinate = coordinates[coordinates.length - 1];
    if (coordinates.length < 2 && focusCoordinate) {
      this.map.flyTo({
        center: focusCoordinate,
        zoom: MAP_FOCUS.singlePointZoom,
        duration,
      });
      return;
    }

    this.map.fitBounds(trailBounds(coordinates), {
      padding: MAP_FOCUS.paddingPx,
      maxZoom: MAP_FOCUS.maxZoom,
      duration,
    });
  }

  private removeMap(): void {
    this.marker.remove();
    this.map?.remove();
    this.map = null;
    this.trailOverlay = null;
    this.mapLoaded = false;
  }
}

function createMarkerElement(): HTMLDivElement {
  const element = document.createElement('div');
  element.className = 'animal-marker';
  element.setAttribute('role', 'img');
  element.setAttribute('aria-label', 'Latest animal position');
  return element;
}

function createTrailOverlay(): SVGSVGElement {
  const overlay = createSvgElement('svg');
  overlay.setAttribute('class', 'trail-overlay');
  overlay.setAttribute('aria-hidden', 'true');
  return overlay;
}

function createTrailSegment(from: ScreenPoint, to: ScreenPoint, color: string): SVGLineElement {
  const segment = createSvgElement('line');
  setAttributes(segment, {
    x1: from.x,
    y1: from.y,
    x2: to.x,
    y2: to.y,
    stroke: color,
    'stroke-width': MAP_TRAIL.width,
    'stroke-linecap': 'round',
  });
  return segment;
}

function createTrailNode(center: ScreenPoint, timestamp: string, color: string): SVGCircleElement {
  const node = createSvgElement('circle');
  node.classList.add('trail-node');
  setAttributes(node, { cx: center.x, cy: center.y, r: MAP_TRAIL.nodeRadius, fill: color });

  const title = createSvgElement('title');
  title.textContent = formatTimestamp(timestamp);
  node.append(title);
  return node;
}

function trailProgress(index: number, count: number): number {
  return count > 1 ? index / (count - 1) : 1;
}

function trailColorAt(progress: number): string {
  const [red, green, blue] = MAP_TRAIL.coldRgb.map((cold, channel) =>
    Math.round(cold + (MAP_TRAIL.hotRgb[channel] - cold) * progress),
  );
  return `rgb(${red}, ${green}, ${blue})`;
}

function createSvgElement<K extends keyof SVGElementTagNameMap>(tagName: K): SVGElementTagNameMap[K] {
  return document.createElementNS(SVG_NAMESPACE, tagName);
}

function setAttributes(element: Element, attributes: Record<string, string | number>): void {
  for (const [name, value] of Object.entries(attributes)) {
    element.setAttribute(name, String(value));
  }
}

function supportsWebGl(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'));
  } catch {
    return false;
  }
}

function toTrailPoints(positions: readonly Position[]): TrailPoint[] {
  const sampled = downsamplePositions(positions, MAP_TRAIL.sampleCount);
  const latest = sampled[sampled.length - 1];
  if (!latest) {
    return [];
  }

  return sampled.map((position): TrailPoint => ({
    coordinate: [normalizeLongitude(position.longitude, latest.longitude), position.latitude],
    timestamp: position.timestamp,
  }));
}

function trailBounds(coordinates: readonly Coordinate[]): [Coordinate, Coordinate] {
  const longitudes = coordinates.map(([longitude]) => longitude);
  const latitudes = coordinates.map(([, latitude]) => latitude);
  return [
    [Math.min(...longitudes), Math.min(...latitudes)],
    [Math.max(...longitudes), Math.max(...latitudes)],
  ];
}

function downsamplePositions(
  positions: readonly Position[],
  maximumCount: number,
): readonly Position[] {
  if (positions.length <= maximumCount) {
    return positions;
  }

  const step = (positions.length - 1) / (maximumCount - 1);
  return Array.from({ length: maximumCount }, (_, index) =>
    positions[Math.round(index * step)],
  );
}

function isOnNearHemisphere(
  [longitude, latitude]: Coordinate,
  [centerLongitude, centerLatitude]: Coordinate,
): boolean {
  const latitudeRad = toRadians(latitude);
  const centerLatitudeRad = toRadians(centerLatitude);
  const cosAngle =
    Math.sin(latitudeRad) * Math.sin(centerLatitudeRad) +
    Math.cos(latitudeRad) *
      Math.cos(centerLatitudeRad) *
      Math.cos(toRadians(longitude - centerLongitude));
  return cosAngle >= 0;
}

function toRadians(degrees: number): number {
  return (degrees * Math.PI) / 180;
}

function normalizeLongitude(longitude: number, referenceLongitude: number): number {
  let normalized = longitude;
  while (normalized - referenceLongitude > 180) {
    normalized -= 360;
  }
  while (normalized - referenceLongitude < -180) {
    normalized += 360;
  }
  return normalized;
}
