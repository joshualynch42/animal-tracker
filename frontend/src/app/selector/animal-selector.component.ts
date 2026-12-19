import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { Animal, AnimalVisibilityChange } from '../models/tracking';
import { AnimalFilterComponent } from './animal-filter.component';

@Component({
  selector: 'app-animal-selector',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [AnimalFilterComponent],
  template: `
    <nav class="selector" aria-label="Choose an animal">
      <app-animal-filter
        [animals]="allAnimals()"
        [hiddenAnimalIds]="hiddenAnimalIds()"
        (visibilityChanged)="visibilityChanged.emit($event)"
      />

      <div class="selector__list">
        @for (animal of animals(); track animal.id) {
          <button
            type="button"
            class="selector__card"
            [class.selector__card--active]="animal.id === selectedAnimalId()"
            [attr.aria-current]="animal.id === selectedAnimalId() ? 'true' : null"
            (click)="selected.emit(animal.id)"
          >
            @if (animal.image_url) {
              <img
                [src]="resolveImageUrl(animal.image_url)"
                [alt]=""
                aria-hidden="true"
              />
            } @else {
              <span class="selector__fallback" aria-hidden="true">
                <i class="pi pi-map-marker"></i>
              </span>
            }
            <span class="selector__name">{{ animal.name }}</span>
          </button>
        }
      </div>
    </nav>
  `,
  styles: `
    :host {
      display: flex;
      min-width: 0;
    }

    .selector {
      display: grid;
      flex: 1;
      grid-template-columns: 6.5rem minmax(0, 1fr);
      align-items: stretch;
      min-width: 0;
      border-top: 1px solid var(--color-border);
      background: var(--color-ocean-deep);
    }

    button {
      min-width: 44px;
      min-height: 44px;
      border: 0;
      color: var(--color-text);
      cursor: pointer;
      touch-action: pan-x;
    }



    .selector__card:hover,
    .selector__card:focus-visible {
      background: var(--color-surface-raised);
      outline: none;
    }

    .selector__list {
      display: flex;
      min-width: 0;
      overflow-x: auto;
      overflow-y: hidden;
      scrollbar-width: thin;
      scrollbar-color: var(--color-accent) var(--color-surface);
      scroll-snap-type: x proximity;
      overscroll-behavior-inline: contain;
      touch-action: pan-x;
    }

    .selector__card {
      flex: 0 0 9.5rem;
      display: grid;
      grid-template-columns: 2.75rem minmax(0, 1fr);
      align-items: center;
      gap: 0.5rem;
      padding: 0.5rem;
      border-right: 1px solid var(--color-border);
      background: transparent;
      scroll-snap-align: start;
      text-align: left;
      transition: background 160ms ease, box-shadow 160ms ease;
    }

    .selector__card--active {
      background: var(--color-surface);
      box-shadow: inset 0 -3px 0 var(--color-accent);
    }

    img,
    .selector__fallback {
      width: 2.75rem;
      height: 2.75rem;
      border-radius: 0.5rem;
      object-fit: cover;
      background: var(--color-surface-raised);
    }

    .selector__fallback {
      display: grid;
      place-items: center;
      color: var(--color-accent);
    }

    .selector__name {
      min-width: 0;
      overflow-wrap: break-word;
      font-size: 0.8125rem;
      font-weight: 700;
    }

    @media (max-width: 850px) {
      .selector {
        grid-template-columns: 5.25rem minmax(0, 1fr);
      }

      .selector__card {
        flex-basis: 8.5rem;
        grid-template-columns: 2.5rem minmax(0, 1fr);
      }

      img,
      .selector__fallback {
        width: 2.5rem;
        height: 2.5rem;
      }
    }
  `,
})
export class AnimalSelectorComponent {
  readonly animals = input<readonly Animal[]>([]);
  readonly allAnimals = input<readonly Animal[]>([]);
  readonly hiddenAnimalIds = input<readonly string[]>([]);
  readonly selectedAnimalId = input<string | null>(null);
  readonly selected = output<string>();
  readonly visibilityChanged = output<AnimalVisibilityChange>();

  resolveImageUrl(imageUrl: string): string {
    return imageUrl.startsWith('/') ? imageUrl : `/data/${imageUrl}`;
  }
}
