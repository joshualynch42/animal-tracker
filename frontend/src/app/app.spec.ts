import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { App } from './app';
import { TrackerStore } from './services/tracker.store';
import { AutoCycleService } from './services/auto-cycle.service';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [{
        provide: TrackerStore,
        useValue: {
          animals: signal([]),
          visibleAnimals: signal([]),
          modeAnimals: signal([]),
          sortedAnimals: signal([]),
          trackingMode: signal('live'),
          hiddenAnimalIds: signal([]),
          selectedAnimalId: signal(null),
          positions: signal([]),
          lastRefreshed: signal(null),
          isOffline: signal(false),
          error: signal(null),
        },
      }, {
        provide: AutoCycleService,
        useValue: {
          enabled: signal(false),
          setEnabled: () => undefined,
          notifyInteraction: () => undefined,
        },
      }],
    })
      .compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    const app = fixture.componentInstance;
    expect(app).toBeTruthy();
  });

  it('should render title', async () => {
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const compiled = fixture.nativeElement as HTMLElement;
    expect(compiled.querySelector('h1')?.textContent).toContain('Animal Tracker');
  });
});
