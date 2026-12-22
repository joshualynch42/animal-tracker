import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Animal, AnimalVisibilityChange } from '../models/tracking';
import { AnimalSelectorComponent } from './animal-selector.component';

describe('AnimalSelectorComponent', () => {
  let fixture: ComponentFixture<AnimalSelectorComponent>;

  const animals: readonly Animal[] = [
    {
      id: 'whale-001',
      name: 'Blue',
      species: 'Blue whale',
      last_updated: '2026-12-18T12:00:00Z',
      latitude: 30,
      longitude: -120,
      position_file: 'positions/whale-001.json',
      status: 'stale',
      source: 'movebank',
    },
    {
      id: 'turtle-001',
      name: 'Green',
      species: 'Green turtle',
      last_updated: '2019-07-28T18:06:31Z',
      latitude: -6,
      longitude: 72,
      position_file: 'positions/turtle-001.json',
      status: 'historical',
      source: 'movebank_repository',
    },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AnimalSelectorComponent],
    }).compileComponents();
    fixture = TestBed.createComponent(AnimalSelectorComponent);
    fixture.componentRef.setInput('animals', animals);
    fixture.componentRef.setInput('selectedAnimalId', 'whale-001');
    fixture.detectChanges();
  });

  it('marks the active animal and emits selection', () => {
    const cards = fixture.nativeElement.querySelectorAll('.selector__card');
    expect(cards[0].getAttribute('aria-current')).toBe('true');

    let selectedId = '';
    fixture.componentInstance.selected.subscribe((id: string) => {
      selectedId = id;
    });
    (cards[1] as HTMLButtonElement).click();

    expect(selectedId).toBe('turtle-001');
  });

  it('provides a filter that emits visibility changes for each animal', () => {
    fixture.componentRef.setInput('modeAnimals', animals);
    fixture.detectChanges();

    let change: AnimalVisibilityChange | undefined;
    fixture.componentInstance.visibilityChanged.subscribe((event: AnimalVisibilityChange) => {
      change = event;
    });

    (fixture.nativeElement.querySelector('.filter__toggle') as HTMLButtonElement).click();
    fixture.detectChanges();

    const checkboxes = fixture.nativeElement.querySelectorAll(
      '.filter__option input',
    ) as NodeListOf<HTMLInputElement>;
    expect(checkboxes).toHaveLength(2);
    checkboxes[1].checked = false;
    checkboxes[1].dispatchEvent(new Event('change'));

    expect(change).toEqual({ animalId: 'turtle-001', visible: false });
  });
});
