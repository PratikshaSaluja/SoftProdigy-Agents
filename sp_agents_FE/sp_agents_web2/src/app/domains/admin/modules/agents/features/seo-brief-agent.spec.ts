import { TestBed } from '@angular/core/testing';
import { Subject } from 'rxjs';
import type { SseEvent } from '@/app/core/api/seo-brief.models';
import { SeoBriefService } from '@/app/core/api/seo-brief.service';
import { SeoBriefAgent } from './seo-brief-agent';

describe('SeoBriefAgent signals', () => {
  let fixture: ReturnType<typeof TestBed.createComponent<SeoBriefAgent>>;
  let component: SeoBriefAgent;
  let mockSeoBriefService: { createBriefStream: ReturnType<typeof vi.fn> };

  beforeEach(async () => {
    mockSeoBriefService = { createBriefStream: vi.fn() };

    await TestBed.configureTestingModule({
      imports: [SeoBriefAgent],
      providers: [{ provide: SeoBriefService, useValue: mockSeoBriefService }],
    }).compileComponents();

    fixture = TestBed.createComponent(SeoBriefAgent);
    component = fixture.componentInstance;

    // Set valid input to pass validation in submit()
    component['keywordsText'] = 'personal injury lawyer';
    component['competitorsText'] = 'example.com';
    component['geoText'] = 'us';
  });

  it('accumulates step labels in steps signal', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    subject.next({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
    subject.next({ type: 'step', label: 'Expanding keyword cluster...' });

    // First step is moved to completed steps when second step arrives
    expect(component['steps']()).toEqual(['Fetching keyword data from SEMrush...']);
    // Second step is the current active step
    expect(component['currentStep']()).toBe('Expanding keyword cluster...');
  });

  it('sets currentStep to the latest step label', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    subject.next({ type: 'step', label: 'Creating Asana task...' });

    expect(component['currentStep']()).toBe('Creating Asana task...');
  });

  it('clears currentStep when result event arrives', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    subject.next({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
    subject.next({
      type: 'result',
      data: {
        title: 'T', meta_description: 'M', target_keyword: 'kw',
        cluster_keywords: [], h1: 'H', h2_headings: [], internal_link_suggestions: [],
        word_count_target: 500, brief_outline: 'O', confidence_score: 0.9, asana_task_id: '1',
      },
    });

    // currentStep label moved to steps on result
    expect(component['steps']()).toEqual(['Fetching keyword data from SEMrush...']);
    expect(component['currentStep']()).toBeNull();
    expect(component['result']()).not.toBeNull();
  });

  it('sets submitting to false and error message on error event', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    subject.next({ type: 'error', message: 'SEMrush API returned 429' });

    expect(component['error']()).toBe('SEMrush API returned 429');
    expect(component['submitting']()).toBe(false);
  });

  it('sets submitting to false on done event', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    expect(component['submitting']()).toBe(true);

    subject.next({ type: 'done' });
    expect(component['submitting']()).toBe(false);
  });

  it('resets steps and currentStep on each new submit()', () => {
    const subject1 = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValueOnce(subject1.asObservable());

    component.submit();
    subject1.next({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
    subject1.complete();

    const subject2 = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValueOnce(subject2.asObservable());

    component.submit();
    expect(component['steps']()).toEqual([]);
    expect(component['currentStep']()).toBeNull();
  });

  it('cancels the previous subscription when submit() is called again', () => {
    const subject1 = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValueOnce(subject1.asObservable());

    component.submit();

    // Start a second submission while first is still open
    const subject2 = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValueOnce(subject2.asObservable());
    component.submit();

    // Events from the first stream should not affect signals (subscription was cancelled)
    subject1.next({ type: 'step', label: 'Should be ignored' });
    expect(component['currentStep']()).toBeNull(); // reset, not set by old stream

    subject2.next({ type: 'step', label: 'New step' });
    expect(component['currentStep']()).toBe('New step');
  });
});
