import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { TrackingMode } from '../models/tracking';

@Component({
  selector: 'app-tracking-mode-toggle',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mode" role="group" aria-label="Animal tracking mode">
      @for (option of options; track option.mode) {
        <button
          type="button"
          class="mode__option"
          [class.mode__option--active]="option.mode === mode()"
          [attr.aria-pressed]="option.mode === mode()"
          (click)="modeChanged.emit(option.mode)"
        >
          {{ option.label }}
        </button>
      }
    </div>
  `,
  styles: `
    :host {
      display: flex;
      min-width: 0;
    }

    .mode {
      display: grid;
      flex: 1;
      grid-template-rows: 1fr 1fr;
      border-right: 1px solid var(--color-border);
    }

    .mode__option {
      min-height: 44px;
      border: 0;
      background: transparent;
      color: var(--color-text-muted);
      font-size: 0.75rem;
      font-weight: 700;
      cursor: pointer;
      touch-action: manipulation;
    }

    .mode__option + .mode__option {
      border-top: 1px solid var(--color-border);
    }

    .mode__option:hover,
    .mode__option:focus-visible {
      background: var(--color-surface-raised);
      outline: none;
    }

    .mode__option--active {
      background: var(--color-surface);
      color: var(--color-text);
      box-shadow: inset 3px 0 0 var(--color-accent);
    }
  `,
})
export class TrackingModeToggleComponent {
  readonly mode = input<TrackingMode>('live');
  readonly modeChanged = output<TrackingMode>();

  protected readonly options: readonly { mode: TrackingMode; label: string }[] = [
    { mode: 'live', label: 'Live' },
    { mode: 'historical', label: 'Historical' },
  ];
}
