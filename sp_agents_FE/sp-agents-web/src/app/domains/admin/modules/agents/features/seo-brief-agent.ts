import { JsonPipe } from '@angular/common';
import { Component, DestroyRef, inject, signal, ChangeDetectionStrategy } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { MatButton } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { Subscription } from 'rxjs';
import { SeoBriefResponseDto } from '@/app/core/api/seo-brief.models';
import { SeoBriefService } from '@/app/core/api/seo-brief.service';

function splitList(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'seo-brief-agent',
  imports: [
    FormsModule,
    MatFormFieldModule,
    MatInputModule,
    MatButton,
    MatIconModule,
    MatProgressSpinnerModule,
    JsonPipe,
  ],
  template: `
    <div class="flex flex-col gap-6">
      <div
        class="flex flex-col items-stretch gap-4 md:flex-row md:flex-wrap md:items-end"
      >
        <mat-form-field class="w-full min-w-0 md:flex-1 md:basis-64">
          <mat-label>Keyword cluster</mat-label>
          <textarea
            matInput
            rows="4"
            placeholder="One keyword per line, or comma-separated"
            [(ngModel)]="keywordsText"
            name="keywords"
          ></textarea>
        </mat-form-field>

        <mat-form-field class="w-full min-w-0 md:flex-1 md:basis-64">
          <mat-label>Geo</mat-label>
          <textarea
            matInput
            rows="4"
            placeholder="e.g. us — one market per line or comma-separated"
            [(ngModel)]="geoText"
            name="geo"
          ></textarea>
        </mat-form-field>

        <mat-form-field class="w-full min-w-0 md:flex-1 md:basis-64">
          <mat-label>Competitors</mat-label>
          <textarea
            matInput
            rows="4"
            placeholder="Domains or names, comma-separated"
            [(ngModel)]="competitorsText"
            name="competitors"
          ></textarea>
        </mat-form-field>

        <div class="flex md:shrink-0 md:pb-2">
          <button
            matButton="filled"
            type="button"
            class="w-full md:w-auto"
            [disabled]="submitting()"
            (click)="submit()"
          >
            Run agent
          </button>
        </div>
      </div>

      @if (error()) {
        <div
          class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-200"
        >
          {{ error() }}
        </div>
      }

      @if (submitting() || steps().length) {
        <div class="flex flex-col gap-1 text-sm">
          @for (step of steps(); track step) {
            <div class="flex items-center gap-2 text-neutral-500">
              <mat-icon class="text-base text-green-500">check_circle</mat-icon>
              {{ step }}
            </div>
          }
          @if (currentStep()) {
            <div class="flex items-center gap-2 text-neutral-700 dark:text-neutral-300">
              <mat-spinner diameter="16" />
              {{ currentStep() }}
            </div>
          }
        </div>
      }

      @if (result(); as brief) {
        <div
          class="rounded-xl border border-neutral-200 bg-neutral-50/80 p-5 dark:border-white/10 dark:bg-white/5"
        >
          <div class="mb-3 text-sm font-semibold tracking-tight">
            Response
          </div>
          <pre
            class="max-h-[480px] overflow-auto rounded-lg bg-white p-4 text-xs leading-relaxed dark:bg-neutral-900"
            >{{ brief | json }}</pre
          >
        </div>
      }
    </div>
  `,
})
export class SeoBriefAgent {
  private seoBrief = inject(SeoBriefService);
  private destroyRef = inject(DestroyRef);
  private activeSubscription: Subscription | null = null;

  protected keywordsText = '';
  protected geoText = 'us';
  protected competitorsText = '';

  protected readonly submitting = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly result = signal<SeoBriefResponseDto | null>(null);
  protected readonly steps = signal<string[]>([]);
  protected readonly currentStep = signal<string | null>(null);

  submit(): void {
    this.error.set(null);
    this.activeSubscription?.unsubscribe();
    this.steps.set([]);
    this.currentStep.set(null);
    this.result.set(null);

    const keyword_cluster = splitList(this.keywordsText);
    const competitors = splitList(this.competitorsText);
    if (!keyword_cluster.length) {
      this.error.set('Add at least one keyword.');
      return;
    }
    if (!competitors.length) {
      this.error.set('Add at least one competitor.');
      return;
    }

    this.submitting.set(true);
    this.activeSubscription = this.seoBrief
      .createBriefStream({
        keyword_cluster,
        geo: this.geoText?.trim() || 'us',
        competitors,
      })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (event) => {
          if (event.type === 'step') {
            const prev = this.currentStep();
            if (prev) {
              this.steps.update((s) => [...s, prev]);
            }
            this.currentStep.set(event.label);
          } else if (event.type === 'result') {
            const prev = this.currentStep();
            if (prev) {
              this.steps.update((s) => [...s, prev]);
            }
            this.result.set(event.data);
            this.currentStep.set(null);
          } else if (event.type === 'error') {
            this.error.set(event.message);
            this.submitting.set(false);
          } else if (event.type === 'done') {
            this.submitting.set(false);
          }
        },
        error: (e: Error) => {
          this.error.set(e.message ?? 'Connection failed');
          this.submitting.set(false);
        },
        complete: () => {
          // Safety net: stream completed without emitting a 'done' event
          // (e.g. server closed connection early). Guard avoids signal write after destroy.
          if (this.submitting()) {
            this.submitting.set(false);
          }
        },
      });
  }
}
