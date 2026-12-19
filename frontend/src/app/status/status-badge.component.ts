import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { TrackingStatus } from '../models/tracking';

@Component({
  selector: 'app-status-badge',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span
      class="status-badge"
      [class.status-badge--recent]="status() === 'recent'"
      [class.status-badge--stale]="status() === 'stale'"
      [class.status-badge--historical]="status() === 'historical'"
      [attr.aria-label]="accessibleLabel()"
    >
      <span class="status-badge__dot" aria-hidden="true"></span>
      {{ label() }}
    </span>
  `,
  styles: `
    .status-badge {
      display: inline-flex;
      min-height: 44px;
      align-items: center;
      gap: 0.625rem;
      padding: 0.625rem 0.875rem;
      border: 1px solid var(--color-border);
      border-radius: 999px;
      color: var(--color-text);
      background: var(--color-surface);
      font-size: 0.8125rem;
      font-weight: 700;
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }

    .status-badge__dot {
      width: 0.625rem;
      height: 0.625rem;
      border-radius: 50%;
      background: currentColor;
    }

    .status-badge--recent { color: var(--color-recent); }
    .status-badge--stale { color: var(--color-stale); }
    .status-badge--historical { color: var(--color-historical); }
  `,
})
export class StatusBadgeComponent {
  readonly status = input.required<TrackingStatus>();
  readonly lastUpdated = input<string | null>(null);
  readonly now = input<Date | null>(null);

  label(): string {
    const status = this.status();
    const timestamp = this.lastUpdated();
    if (!timestamp) {
      return status;
    }

    const relative = formatRelativeTime(timestamp, this.now() ?? new Date());
    if (status === 'historical') {
      return `Historical · ${relative}`;
    }
    if (status === 'stale') {
      return `Stale · ${relative}`;
    }
    return `Recent · ${relative}`;
  }

  accessibleLabel(): string {
    return `${this.label()} tracking status`;
  }
}

export function formatRelativeTime(timestamp: string, now: Date): string {
  const parsed = new Date(timestamp);
  if (Number.isNaN(parsed.getTime())) {
    return 'Last seen time unavailable';
  }

  const elapsedMs = Math.max(0, now.getTime() - parsed.getTime());
  const elapsedMinutes = Math.floor(elapsedMs / (60 * 1000));
  if (elapsedMinutes < 1) {
    return 'Last seen just now';
  }
  if (elapsedMinutes < 60) {
    return `Last seen ${elapsedMinutes} min ago`;
  }

  const elapsedHours = Math.floor(elapsedMinutes / 60);
  if (elapsedHours < 24) {
    return `Last seen ${elapsedHours} hr ago`;
  }

  const elapsedDays = Math.floor(elapsedHours / 24);
  if (elapsedDays < 30) {
    return `Last seen ${elapsedDays} ${elapsedDays === 1 ? 'day' : 'days'} ago`;
  }

  const elapsedMonths = Math.floor(elapsedDays / 30);
  if (elapsedMonths < 12) {
    return `Last seen ${elapsedMonths} ${elapsedMonths === 1 ? 'month' : 'months'} ago`;
  }

  const elapsedYears = Math.floor(elapsedDays / 365);
  return `Last seen ${elapsedYears} ${elapsedYears === 1 ? 'year' : 'years'} ago`;
}
