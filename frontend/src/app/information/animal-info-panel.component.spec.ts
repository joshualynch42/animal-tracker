import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Animal } from '../models/tracking';
import { AnimalInfoPanelComponent } from './animal-info-panel.component';

describe('AnimalInfoPanelComponent', () => {
  let fixture: ComponentFixture<AnimalInfoPanelComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AnimalInfoPanelComponent],
    }).compileComponents();
    fixture = TestBed.createComponent(AnimalInfoPanelComponent);
  });

  it('shows an animal and hides missing optional fields', () => {
    const animal: Animal = {
      id: 'whale-001',
      name: 'Blue',
      species: 'Blue whale',
      last_updated: '2026-12-18T12:00:00Z',
      latitude: 30.1234,
      longitude: -120.4321,
      position_file: 'positions/whale-001.json',
      status: 'historical',
      source: 'movebank_repository',
    };

    fixture.componentRef.setInput('animal', animal);
    fixture.detectChanges();

    const element = fixture.nativeElement as HTMLElement;
    expect(element.textContent).toContain('Blue');
    expect(element.textContent).toContain('Blue whale');
    expect(element.textContent).toContain('Historical');
    expect(element.textContent).not.toContain('Distance travelled');
    expect(element.textContent).not.toContain('Fun fact');
    expect(element.querySelector('img')).toBeNull();
    expect(element.querySelector('.info-panel__fallback')).not.toBeNull();
  });

  it('shows image, distance, facts and image credit when available', () => {
    const animal: Animal = {
      id: 'turtle-001',
      name: 'Green',
      species: 'Green turtle',
      image_url: 'images/green-turtle.jpg',
      last_updated: '2026-12-18T12:00:00Z',
      latitude: -6,
      longitude: 72,
      position_file: 'positions/turtle-001.json',
      status: 'recent',
      source: 'movebank',
      distance_km: 1234.5,
      image_credit: 'Illustration; CC0',
      diet: 'Seagrass and algae',
      native_range: 'Tropical seas',
      fun_fact: 'Named for its fat, not its shell.',
    };

    fixture.componentRef.setInput('animal', animal);
    fixture.detectChanges();

    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('img')?.getAttribute('src')).toBe(
      '/data/images/green-turtle.jpg',
    );
    expect(element.textContent).toContain('1,234.5 km');
    expect(element.textContent).toContain('Seagrass and algae');
    expect(element.textContent).toContain('Tropical seas');
    expect(element.textContent).toContain('Named for its fat, not its shell.');
    expect(element.textContent).toContain('Illustration; CC0');
  });
});
