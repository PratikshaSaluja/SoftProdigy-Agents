import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { DatePipe } from '@angular/common';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import type { Memory } from '../../models/memory.model';

@Component({
  selector: 'memory-timeline',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DatePipe, MatButtonModule, MatIconModule],
  template: `
    <div class="flex flex-col gap-0">
      @for (memory of memories(); track memory.id) {
        <div class="flex gap-4 pb-6 last:pb-0">
          <div class="flex flex-col items-center gap-1">
            <div
              class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neutral-100 dark:bg-neutral-800"
            >
              <mat-icon
                class="!h-4 !w-4 !text-base text-neutral-500 dark:text-neutral-400"
                [svgIcon]="iconFor(memory)"
              />
            </div>
            <div class="w-px flex-1 bg-neutral-200 dark:bg-neutral-700"></div>
          </div>
          <div class="min-w-0 flex-1 pb-2">
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="text-xs text-neutral-400">
                    {{ memory.createdAt | date: 'MMM d, y' }}
                  </span>
                  <span class="text-xs text-neutral-300 dark:text-neutral-600">·</span>
                  <span class="text-xs text-neutral-400">{{ memory.agentId }}</span>
                </div>
                <p class="mt-1 text-sm leading-relaxed text-neutral-800 dark:text-neutral-200">
                  {{ memory.content }}
                </p>
                @if (memory.tags.length) {
                  <div class="mt-2 flex flex-wrap gap-1">
                    @for (tag of memory.tags; track tag) {
                      <span
                        class="rounded-full border border-neutral-200 bg-neutral-50 px-2 py-0.5 text-xs text-neutral-500 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-400"
                      >
                        {{ tag }}
                      </span>
                    }
                  </div>
                }
              </div>
              <button
                mat-icon-button
                type="button"
                (click)="deleteRequested.emit(memory)"
                aria-label="Delete memory"
                class="shrink-0 text-neutral-400 hover:text-red-600 dark:text-neutral-500 dark:hover:text-red-400"
              >
                <mat-icon class="!h-4 !w-4" svgIcon="trash-2" />
              </button>
            </div>
          </div>
        </div>
      } @empty {
        <p class="text-sm text-neutral-400 dark:text-neutral-500">
          No memories yet. Use <strong class="font-medium text-neutral-500 dark:text-neutral-400">Add memory</strong> above, Discord
          <code class="rounded bg-neutral-100 px-1 dark:bg-neutral-800">/memory add</code>, or agent runs.
        </p>
      }
    </div>
  `,
})
export class MemoryTimeline {
  memories = input.required<Memory[]>();
  deleteRequested = output<Memory>();

  /** Single neutral icon (set avoids depending on icon packs for table/link variants). */
  iconFor(_m: Memory): string {
    return 'info';
  }
}
