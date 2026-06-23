import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  inject,
  input,
  model,
  output,
  signal,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { UiSkeletonBlock } from '@/app/shared/ui/ui-skeleton-block';
import type { Agent } from '../../models/agent.model';
import { SpeechService } from '../../services/speech.service';
import { AgentSelector } from '../agent-selector/agent-selector';
import { ClientContextSelector } from '../client-context-selector/client-context-selector';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'chat-input',
  host: {
    class: 'flex h-full min-h-0 w-full min-w-0 flex-1 flex-col',
    '(window:keydown)': 'onWindowKeydown($event)',
  },
  imports: [
    FormsModule,
    MatButtonModule,
    MatIconModule,
    MatTooltipModule,
    AgentSelector,
    ClientContextSelector,
    UiSkeletonBlock,
  ],
  template: `
    <form (ngSubmit)="submit()" class="flex h-full min-h-0 w-full min-w-0 flex-1 flex-col">
      <div
        class="flex h-full min-h-0 w-full min-w-0 flex-1 flex-wrap items-stretch gap-2 rounded-2xl border border-neutral-200 bg-white px-3 py-2 shadow-sm dark:border-neutral-700 dark:bg-neutral-900 sm:flex-nowrap sm:px-4 sm:py-3"
      >
        <textarea
          class="max-h-full min-h-[2.75rem] min-w-0 flex-1 basis-0 self-stretch resize-none overflow-y-auto bg-transparent text-sm leading-relaxed outline-none placeholder:text-neutral-400"
          rows="1"
          placeholder="Message…"
          [(ngModel)]="text"
          name="message"
          (keydown.enter)="onEnter($event)"
          (input)="autoGrow($event)"
        ></textarea>

        <!-- Mic + client context (Client agent) + agent selector, then send -->
        <div class="flex h-full min-h-0 shrink-0 items-center gap-0.5 self-stretch">
          @if (speech.isSupported) {
            <button
              type="button"
              mat-icon-button
              class="shrink-0 transition-[box-shadow] duration-200"
              [matTooltip]="voiceTooltip()"
              [attr.aria-label]="speech.isListening() ? 'Stop voice input' : 'Start voice input'"
              [attr.aria-pressed]="speech.isListening()"
              [class.text-red-500]="speech.isListening()"
              [class.ring-2]="speech.isListening()"
              [class.ring-primary-500/60]="speech.isListening()"
              [class.rounded-full]="speech.isListening()"
              (click)="toggleVoice()"
            >
              <mat-icon [svgIcon]="speech.isListening() ? 'square' : 'mic'" />
            </button>
          }
          @if (showClientPicker()) {
            @if (clientsLoading()) {
              <ui-skeleton-block
                className="h-10 w-[9rem] max-w-[35vw] shrink-0 rounded-lg"
              />
            } @else {
              <client-context-selector
                class="min-w-0 shrink-0"
                [clients]="clients()"
                [(selectedClientId)]="selectedClientId"
                [disabled]="disabled()"
              />
            }
          }
          @if (showCanvaConnect()) {
            <button
              type="button"
              mat-stroked-button
              class="shrink-0 !text-xs"
              [disabled]="disabled() || canvaConnecting()"
              (click)="onCanvaConnectClick()"
            >
              @if (canvaConnecting()) {
                Connecting…
              } @else if (canvaConnected()) {
                Canva connected
              } @else {
                Connect Canva
              }
            </button>
          }
          @if (agentsLoading()) {
            <ui-skeleton-block
              className="h-10 w-[9.5rem] max-w-[40vw] shrink-0 rounded-lg"
            />
          } @else {
            <agent-selector
              class="min-w-0 shrink-0"
              [agents]="agents()"
              [(selectedAgentId)]="selectedAgentId"
            />
          }
        </div>

        <div class="flex shrink-0 self-stretch items-center" [matTooltip]="sendTooltip()">
          <button
            type="submit"
            mat-icon-button
            [disabled]="!text().trim() || disabled() || !selectedAgentId()"
          >
            <mat-icon svgIcon="send" />
          </button>
        </div>
      </div>

      @if (speech.isListening()) {
        <div
          class="mt-1.5 flex min-w-0 flex-wrap items-center gap-2 px-0.5 text-xs text-neutral-500 dark:text-neutral-400"
          aria-live="polite"
          aria-atomic="true"
        >
          <span
            class="inline-flex items-center gap-1.5 font-medium text-primary-600 dark:text-primary-400"
          >
            <span
              class="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-primary-500"
              aria-hidden="true"
            ></span>
            Listening…
          </span>
          @if (speech.interimTranscript()) {
            <span class="min-w-0 truncate text-neutral-700 dark:text-neutral-200">{{
              speech.interimTranscript()
            }}</span>
          }
        </div>
      }

      @if (speech.lastError(); as err) {
        <div
          class="mt-1.5 flex flex-wrap items-start gap-2 px-0.5 text-xs text-red-600 dark:text-red-400"
          role="alert"
        >
          <span class="min-w-0 flex-1">{{ err }}</span>
          <button
            type="button"
            class="shrink-0 underline decoration-dotted underline-offset-2 hover:text-red-800 dark:hover:text-red-300"
            (click)="speech.clearError()"
          >
            Dismiss
          </button>
        </div>
      }

      @if (validationError(); as err) {
        <div
          class="mt-1.5 flex items-center gap-1.5 px-1 text-xs font-medium text-red-500 dark:text-red-400"
          role="alert"
        >
          <span class="min-w-0 flex-1">{{ err }}</span>
        </div>
      }
    </form>
  `,
})
export class ChatInput {
  readonly send = output<string>();
  readonly disabled = input(false);

  readonly agents = input<Agent[]>([]);
  readonly agentsLoading = input(false);
  readonly selectedAgentId = model<string>('');

  /** Shown when the Client agent is selected — scopes memory + CRM context in the API. */
  readonly showClientPicker = input(false);
  readonly showCanvaConnect = input(false);
  readonly canvaConnected = input(false);
  readonly canvaConnecting = input(false);
  readonly connectCanva = output<void>();
  readonly disconnectCanva = output<void>();
  readonly clients = input<{ id: string; name: string }[]>([]);
  readonly clientsLoading = input(false);
  readonly selectedClientId = model<string | null>(null);

  readonly text = signal('');
  readonly validationError = signal<string | null>(null);

  protected readonly speech = inject(SpeechService);
  private readonly destroyRef = inject(DestroyRef);

  protected onCanvaConnectClick(): void {
    if (this.canvaConnected()) {
      this.disconnectCanva.emit();
      return;
    }
    this.connectCanva.emit();
  }

  protected voiceTooltip(): string {
    if (this.speech.isListening()) {
      return 'Stop and use transcribed text (Esc)';
    }
    return 'Speak your message (browser may ask for microphone access)';
  }

  protected onWindowKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Escape' || !this.speech.isListening()) return;
    event.preventDefault();
    this.speech.stop();
  }

  sendTooltip(): string {
    if (this.disabled()) return 'Please wait...';
    if (!this.selectedAgentId()) return 'Please select an agent first';
    if (!this.text().trim()) return 'Type a message to send';
    return 'Send';
  }

  submit(): void {
    if (!this.selectedAgentId()) {
      this.validationError.set('Please select an agent to send your message.');
      setTimeout(() => this.validationError.set(null), 3000);
      return;
    }
    const value = this.text().trim();
    if (!value || this.disabled()) return;
    this.validationError.set(null);
    this.send.emit(value);
    this.text.set('');
  }

  onEnter(event: Event): void {
    const ke = event as KeyboardEvent;
    if (!ke.shiftKey) {
      ke.preventDefault();
      this.submit();
    }
  }

  autoGrow(event: Event): void {
    const el = event.target as HTMLTextAreaElement;
    const row = el.parentElement;
    el.style.height = 'auto';
    let cap = Number.POSITIVE_INFINITY;
    if (row instanceof HTMLElement && row.clientHeight > 0) {
      cap = Math.max(48, row.clientHeight - 12);
    }
    el.style.height = `${Math.min(el.scrollHeight, cap)}px`;
  }

  toggleVoice(): void {
    if (this.disabled()) return;
    if (this.speech.isListening()) {
      this.speech.stop();
      return;
    }
    this.speech.clearError();
    this.speech
      .listen()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (transcript) => {
          this.text.set((this.text() + ' ' + transcript).trimStart());
          this.speech.clearError();
        },
        error: () => undefined,
      });
  }
}
