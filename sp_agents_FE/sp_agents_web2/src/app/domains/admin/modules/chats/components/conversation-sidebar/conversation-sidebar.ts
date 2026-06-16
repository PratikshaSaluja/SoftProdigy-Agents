import { Component, computed, input, output, ChangeDetectionStrategy } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { RouterLink } from '@angular/router';
import type { Conversation } from '../../models/conversation.model';

type ConversationGroup = { label: string; items: Conversation[] };

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'conversation-sidebar',
  imports: [RouterLink, MatButtonModule, MatIconModule, MatTooltipModule],
  template: `
    <div class="flex h-full flex-col p-3">
      <!-- Conversation groups -->
      <div class="flex-auto overflow-y-auto">
        @for (group of groups(); track group.label) {
          <div class="mt-4">
            <div class="px-2 text-xs font-semibold uppercase tracking-wide text-neutral-400">
              {{ group.label }}
            </div>
            @for (conv of group.items; track conv.id) {
              <div
                class="group mt-1 flex items-center justify-between rounded-lg px-3 py-2 text-sm hover:bg-neutral-100 dark:hover:bg-neutral-800"
                [class.bg-neutral-100]="activeId() === conv.id"
                [class.dark:bg-neutral-800]="activeId() === conv.id"
              >
                <a
                  class="min-w-0 flex-1 truncate rounded-md outline-none focus-visible:ring-2 focus-visible:ring-neutral-400 dark:focus-visible:ring-neutral-500"
                  [routerLink]="['/admin/chats', conv.id]"
                >
                  {{ conv.title }}
                </a>
                <button
                  mat-icon-button
                  type="button"
                  class="h-6 w-6 shrink-0 opacity-0 group-hover:opacity-100"
                  [matTooltip]="'Delete'"
                  [attr.aria-label]="'Delete conversation ' + conv.title"
                  (click)="deleteConv.emit(conv.id)"
                >
                  <mat-icon class="text-base" svgIcon="trash-2" />
                </button>
              </div>
            }
          </div>
        }
      </div>
    </div>
  `,
})
export class ConversationSidebar {
  readonly conversations = input<Conversation[]>([]);
  readonly activeId = input<string | null>(null);

  readonly deleteConv = output<string>();

  readonly groups = computed<ConversationGroup[]>(() => {
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const yesterday = new Date(today);
    yesterday.setDate(today.getDate() - 1);
    const last7 = new Date(today);
    last7.setDate(today.getDate() - 7);

    const buckets: Record<string, Conversation[]> = {
      Today: [],
      Yesterday: [],
      'Last 7 days': [],
      Older: [],
    };

    for (const conv of this.conversations()) {
      const d = new Date(conv.updatedAt);
      if (d >= today) buckets['Today'].push(conv);
      else if (d >= yesterday) buckets['Yesterday'].push(conv);
      else if (d >= last7) buckets['Last 7 days'].push(conv);
      else buckets['Older'].push(conv);
    }

    return Object.entries(buckets)
      .filter(([, items]) => items.length > 0)
      .map(([label, items]) => ({ label, items }));
  });
}
