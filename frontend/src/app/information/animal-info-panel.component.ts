import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { Animal, Position } from '../models/tracking';
import { StatusBadgeComponent } from '../status/status-badge.component';
import { formatTimestamp } from '../utils/format-timestamp';

@Component({
  selector: 'app-animal-info-panel',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [StatusBadgeComponent],
  template: `
    @if (animal(); as animal) {
      <section class="info-panel" aria-labelledby="animal-name">
        @if (animal.image_url) {
          <img
            class="info-panel__photo"
            [src]="resolveImageUrl(animal.image_url)"
            [alt]="animal.name"
          />
        } @else {
          <span class="info-panel__fallback" aria-hidden="true">
            <i class="pi pi-map-marker"></i>
          </span>
        }

        <div class="info-panel__identity">
          <p class="info-panel__species">{{ animal.species }}</p>
          <h2 id="animal-name">{{ animal.name }}</h2>
          <app-status-badge
            [status]="animal.status"
            [lastUpdated]="latestPosition()?.timestamp ?? animal.last_updated"
          />
        </div>

        <dl class="info-panel__details">
          <div>
            <dt>Last recorded</dt>
            <dd>{{ formatTimestamp(latestPosition()?.timestamp ?? animal.last_updated) }}</dd>
          </div>
          <div>
            <dt>Position</dt>
            <dd>{{ formatLatitude(animal.latitude) }}, {{ formatLongitude(animal.longitude) }}</dd>
          </div>
          @if (animal.distance_km !== undefined) {
            <div>
              <dt>Distance travelled</dt>
              <dd>{{ formatDistance(animal.distance_km) }}</dd>
            </div>
          }
          <div>
            <dt>Source</dt>
            <dd>{{ formatSource(animal.source) }}</dd>
          </div>
          @if (animal.diet) {
            <div>
              <dt>Diet</dt>
              <dd>{{ animal.diet }}</dd>
            </div>
          }
          @if (animal.native_range) {
            <div>
              <dt>Native to</dt>
              <dd>{{ animal.native_range }}</dd>
            </div>
          }
        </dl>

        @if (animal.fun_fact) {
          <p class="info-panel__fact"><span>Fun fact</span> {{ animal.fun_fact }}</p>
        }

        @if (animal.image_credit) {
          <p class="info-panel__credit">Image: {{ animal.image_credit }}</p>
        }
      </section>
    }
  `,
  styles: `
    .info-panel {
      display: grid;
      grid-template-columns: 7.5rem minmax(0, 1fr) minmax(0, 2.2fr);
      align-items: center;
      gap: 1rem;
      padding: 0.75rem 1.25rem;
      border-top: 1px solid var(--color-border);
      background: rgba(13, 27, 42, 0.96);
    }

    .info-panel__photo,
    .info-panel__fallback {
      width: 7.5rem;
      height: 6.5rem;
      border-radius: 0.5rem;
      background: var(--color-surface-raised);
    }

    .info-panel__photo {
      object-fit: cover;
    }

    .info-panel__fallback {
      display: grid;
      place-items: center;
      color: var(--color-accent);
      font-size: 2rem;
    }

    .info-panel__identity {
      min-width: 0;
    }

    .info-panel__species {
      margin: 0 0 0.25rem;
      color: var(--color-accent);
      font-size: 0.75rem;
      font-weight: 700;
      letter-spacing: 0.12em;
      text-transform: uppercase;
    }

    h2 {
      margin: 0 0 0.75rem;
      font-family: var(--font-display);
      font-size: clamp(1.5rem, 3vw, 2.25rem);
    }

    .info-panel__details {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 0.75rem 1.25rem;
      margin: 0;
    }

    .info-panel__details div {
      min-width: 0;
    }

    dt {
      margin-bottom: 0.25rem;
      color: var(--color-text-muted);
      font-size: 0.6875rem;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }

    dd {
      margin: 0;
      overflow-wrap: anywhere;
      font-size: 0.875rem;
    }

    .info-panel__fact {
      grid-column: 1 / -1;
      margin: 0;
      font-size: 0.8125rem;
    }

    .info-panel__fact span {
      color: var(--color-accent);
      font-size: 0.6875rem;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }

    .info-panel__credit {
      grid-column: 1 / -1;
      margin: 0;
      color: var(--color-text-muted);
      font-size: 0.6875rem;
    }

    @media (max-width: 850px) {
      .info-panel {
        grid-template-columns: 6.5rem minmax(10rem, 1fr);
      }

      .info-panel__photo,
      .info-panel__fallback {
        width: 6.5rem;
        height: 6.5rem;
      }

      .info-panel__details {
        grid-column: 1 / -1;
      }
    }
  `,
})
export class AnimalInfoPanelComponent {
  readonly animal = input<Animal | null>(null);
  readonly latestPosition = input<Position | null>(null);
  protected readonly formatTimestamp = formatTimestamp;

  resolveImageUrl(imageUrl: string): string {
    return imageUrl.startsWith('/') ? imageUrl : `/data/${imageUrl}`;
  }

  formatLatitude(latitude: number): string {
    return `${Math.abs(latitude).toFixed(4)}°${latitude >= 0 ? 'N' : 'S'}`;
  }

  formatLongitude(longitude: number): string {
    return `${Math.abs(longitude).toFixed(4)}°${longitude >= 0 ? 'E' : 'W'}`;
  }

  formatDistance(distanceKm: number): string {
    return `${distanceKm.toLocaleString(undefined, {
      maximumFractionDigits: 1,
    })} km`;
  }

  formatSource(source: string): string {
    return source.replaceAll('_', ' ');
  }
}
