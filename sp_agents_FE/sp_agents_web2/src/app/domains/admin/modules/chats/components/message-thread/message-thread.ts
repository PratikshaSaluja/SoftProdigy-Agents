import {
  ChangeDetectionStrategy,
  Component,
  effect,
  ElementRef,
  inject,
  input,
} from '@angular/core';
import type { Message, PendingMessage } from '../../models/message.model';
import { MessageBubble } from '../message-bubble/message-bubble';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'message-thread',
  // Host fills the flex slot and is the scroll container (must match ElementRef below).
  host: { class: 'flex min-h-0 flex-1 flex-col overflow-y-auto' },
  imports: [MessageBubble],
  template: `
    <div class="flex flex-col gap-2 px-4 py-4">
      @if (messages().length === 0 && !pending()) {
        <div class="flex flex-1 items-center justify-center py-16 text-sm text-neutral-400">
          Start the conversation below.
        </div>
      }

      @for (msg of messages(); track msg.id) {
        <message-bubble [message]="msg" />
      }

      @if (pending()) {
        <message-bubble [message]="pending()!" />
      }
    </div>
  `,
})
export class MessageThread {
  readonly messages = input<Message[]>([]);
  readonly pending = input<PendingMessage | null>(null);

  private readonly host = inject(ElementRef<HTMLElement>);

  constructor() {
    effect(() => {
      this.messages();
      this.pending();

      // Defer past this frame so flex layout and message nodes have real scrollHeight
      // (fixes staying at top when opening a conversation).
      requestAnimationFrame(() => {
        requestAnimationFrame(() => this.scrollHostToBottom());
      });
    });
  }

  private scrollHostToBottom(): void {
    const el = this.host.nativeElement;
    el.scrollTop = el.scrollHeight;
  }
}
