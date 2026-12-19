import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';
import { Animal, AnimalVisibilityChange } from '../models/tracking';

@Component({
  selector: 'app-animal-filter',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <button
      type="button"
      class="filter__toggle"
      [attr.aria-expanded]="isOpen()"
      (click)="isOpen.set(!isOpen())"
    >
      <i class="pi pi-filter" aria-hidden="true"></i>
      <span>Filter</span>
      <span class="filter__count">{{ visibleCount() }} of {{ animals().length }}</span>
    </button>

    @if (isOpen()) {
      <fieldset class="filter__panel">
        <legend>Animals shown</legend>
        @for (animal of animals(); track animal.id) {
          <label class="filter__option">
            <input
              type="checkbox"
              [checked]="isVisible(animal.id)"
              [disabled]="isOnlyVisible(animal.id)"
              (change)="onToggle(animal.id, $event)"
            />
            <span>{{ animal.name }}</span>
          </label>
        }
      </fieldset>
    }
  `,
  styles: `
    :host {
      position: relative;
      display: flex;
      min-width: 0;
    }

    button {
      min-width: 44px;
      min-height: 44px;
      border: 0;
      color: var(--color-text);
      cursor: pointer;
      touch-action: manipulation;
    }

    .filter__toggle {
      flex: 1;
      display: grid;
      place-items: center;
      align-content: center;
      gap: 0.35rem;
      border-right: 1px solid var(--color-border);
      background: transparent;
      font-size: 0.75rem;
    }

    .filter__toggle:hover,
    .filter__toggle:focus-visible,
    .filter__toggle[aria-expanded='true'] {
      background: var(--color-surface-raised);
      outline: none;
    }

    .filter__toggle .pi {
      color: var(--color-accent);
      font-size: 1.25rem;
    }

    .filter__count {
      color: var(--color-text-muted);
      font-size: 0.6875rem;
    }

    .filter__panel {
      position: absolute;
      left: 0;
      bottom: 100%;
      z-index: 10;
      display: grid;
      gap: 0.25rem;
      min-width: 14rem;
      max-height: 60vh;
      margin: 0 0 0.5rem;
      padding: 0.5rem 0.75rem;
      overflow-y: auto;
      border: 1px solid var(--color-border);
      border-radius: 0.5rem;
      background: var(--color-ocean-deep);
    }

    legend {
      padding: 0 0.25rem;
      color: var(--color-text-muted);
      font-size: 0.6875rem;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }

    .filter__option {
      display: flex;
      align-items: center;
      gap: 0.75rem;
      min-height: 44px;
      font-size: 0.875rem;
      cursor: pointer;
    }

    .filter__option:has(input:disabled) {
      cursor: not-allowed;
      opacity: 0.5;
    }

    .filter__option input {
      width: 1.5rem;
      height: 1.5rem;
      accent-color: var(--color-accent);
    }
  `,
})
export class AnimalFilterComponent {
  readonly animals = input<readonly Animal[]>([]);
  readonly hiddenAnimalIds = input<readonly string[]>([]);
  readonly visibilityChanged = output<AnimalVisibilityChange>();

  protected readonly isOpen = signal(false);
  private readonly hiddenIds = computed(() => new Set(this.hiddenAnimalIds()));
  protected readonly visibleCount = computed(
    () => this.animals().filter((animal) => !this.hiddenIds().has(animal.id)).length,
  );

  protected isVisible(animalId: string): boolean {
    return !this.hiddenIds().has(animalId);
  }

  protected isOnlyVisible(animalId: string): boolean {
    return this.visibleCount() === 1 && this.isVisible(animalId);
  }

  protected onToggle(animalId: string, event: Event): void {
    const visible = (event.target as HTMLInputElement).checked;
    this.visibilityChanged.emit({ animalId, visible });
  }
}
