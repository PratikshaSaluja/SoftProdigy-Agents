import { Component, computed, input, ChangeDetectionStrategy, signal } from '@angular/core';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatIconModule } from '@angular/material/icon';
import { MarkdownComponent } from 'ngx-markdown';
import type { Message, PendingMessage } from '../../models/message.model';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'message-bubble',
  imports: [MatProgressSpinnerModule, MarkdownComponent, MatIconModule],
  template: `
    <div
      class="flex gap-3 px-4 py-3"
      [class.flex-row-reverse]="isUser()"
    >
      <!-- Avatar -->
      <div
        class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full text-xs font-semibold"
        [class.bg-indigo-600]="!isUser()"
        [class.text-white]="!isUser()"
        [class.bg-neutral-200]="isUser()"
        [class.dark:bg-neutral-700]="isUser()"
      >
        {{ isUser() ? 'U' : agentInitial() }}
      </div>

      <!-- Content bubble -->
      <div class="max-w-[80%]">
        @if (isUser()) {
          <div class="flex flex-col items-end gap-1">
            <div class="rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-2.5 text-sm text-white">
              {{ textContent() }}
            </div>
            <button
              class="flex items-center text-neutral-400 hover:text-neutral-600 transition-colors dark:hover:text-neutral-300 outline-none"
              (click)="copyText(textContent())"
              [title]="isCopied() ? 'Copied!' : 'Copy text'"
            >
              <mat-icon [svgIcon]="isCopied() ? 'check' : 'copy'" class="!w-3.5 !h-3.5" />
            </button>
          </div>
        } @else if (isPending()) {
          <div class="rounded-2xl rounded-tl-sm bg-neutral-100 px-4 py-2.5 text-sm dark:bg-neutral-800">
            @if (pendingSteps().length > 0) {
              <div class="mb-2 flex flex-col gap-1">
                @for (step of pendingSteps(); track step) {
                  <div class="flex items-center gap-2 text-xs text-neutral-500">
                    <mat-progress-spinner diameter="12" mode="indeterminate" />
                    {{ step }}
                  </div>
                }
              </div>
            } @else {
              <div class="flex items-center gap-2 text-neutral-400">
                <mat-progress-spinner diameter="14" mode="indeterminate" />
                <span class="text-xs">Thinking…</span>
              </div>
            }
            @if (pendingError()) {
              <div class="mt-2 text-xs text-red-600">{{ pendingError() }}</div>
            }
          </div>
        } @else if (isJsonContent()) {
          <div class="rounded-2xl rounded-tl-sm bg-neutral-100 px-4 py-3 dark:bg-neutral-800">
            <div class="mb-1 text-xs font-semibold text-neutral-400">{{ agentBadge() }}</div>
            <pre class="overflow-x-auto text-xs">{{ jsonFormatted() }}</pre>
          </div>
        } @else {
          <div class="rounded-2xl rounded-tl-sm bg-neutral-100 px-4 py-2.5 dark:bg-neutral-800">
            <div class="mb-1 text-xs font-semibold text-neutral-400">{{ agentBadge() }}</div>
            <markdown class="prose prose-sm dark:prose-invert max-w-none text-sm" [data]="textContent()" />
          </div>
        }
      </div>
    </div>
  `,
})
export class MessageBubble {
  readonly message = input.required<Message | PendingMessage>();
  readonly isCopied = signal(false);

  readonly isUser = computed(() => this.message().role === 'user');
  readonly isPending = computed(() => {
    const m = this.message();
    return 'isStreaming' in m && (m as PendingMessage).isStreaming;
  });
  readonly isJsonContent = computed(() => {
    const content = this.message().content;
    return content !== null && typeof content === 'object';
  });

  readonly textContent = computed(() => {
    const content = this.message().content;
    return typeof content === 'string' ? content : '';
  });

  readonly jsonFormatted = computed(() => {
    const content = this.message().content;
    return typeof content === 'object' && content !== null
      ? JSON.stringify(content, null, 2)
      : '';
  });

  readonly agentBadge = computed(() => {
    const msg = this.message();
    const id = 'agentId' in msg ? (msg as Message).agentId : (msg as PendingMessage).agentId;
    return id ? id.replace('_', ' ').toUpperCase() : 'AGENT';
  });

  readonly agentInitial = computed(() => this.agentBadge().charAt(0));

  readonly pendingSteps = computed(() => (this.message() as PendingMessage).steps ?? []);

  readonly pendingError = computed(() => (this.message() as PendingMessage).error ?? null);

  copyText(text: string) {
    navigator.clipboard.writeText(text).then(() => {
      this.isCopied.set(true);
      setTimeout(() => {
        this.isCopied.set(false);
      }, 2000);
    });
  }
}
