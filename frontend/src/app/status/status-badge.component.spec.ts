import { ComponentFixture, TestBed } from '@angular/core/testing';
import { StatusBadgeComponent } from './status-badge.component';

describe('StatusBadgeComponent', () => {
  let fixture: ComponentFixture<StatusBadgeComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [StatusBadgeComponent],
    }).compileComponents();
    fixture = TestBed.createComponent(StatusBadgeComponent);
  });

  it('renders recent, stale and historical status classes', () => {
    const now = new Date('2026-12-18T12:00:00Z');

    for (const status of ['recent', 'stale', 'historical'] as const) {
      fixture.componentRef.setInput('status', status);
      fixture.componentRef.setInput('lastUpdated', '2026-12-10T12:00:00Z');
      fixture.componentRef.setInput('now', now);
      fixture.detectChanges();

      const badge = fixture.nativeElement.querySelector('.status-badge') as HTMLElement;
      expect(badge.classList.contains(`status-badge--${status}`)).toBe(true);
      expect(badge.textContent?.toLowerCase()).toContain(status);
      expect(badge.textContent).toContain('Last seen');
    }
  });
});
