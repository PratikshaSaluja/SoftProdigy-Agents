import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  effect,
  inject,
  model,
  OnInit,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import {
  ActivatedRoute,
  Router,
  RouterLink,
  RouterLinkActive,
} from '@angular/router';
import {
  catchError,
  EMPTY,
  finalize,
  map,
  Subscription,
  switchMap,
  tap,
} from 'rxjs';
import { ClientConfirmDialog } from '@/app/domains/admin/modules/clients/components/client-confirm-dialog/client-confirm-dialog';
import { ClientService } from '@/app/domains/admin/modules/clients/services/client.service';
import { ConversationListSkeleton } from '@/app/shared/ui/conversation-list-skeleton';
import { MessageThreadSkeleton } from '@/app/shared/ui/message-thread-skeleton';
import type { Agent } from '../../models/agent.model';
import type { Conversation } from '../../models/conversation.model';
import type { Message, PendingMessage } from '../../models/message.model';
import { ChatService } from '../../services/chat.service';
import { CanvaIntegrationService } from '../../services/canva-integration.service';
import { StreamService } from '../../services/stream.service';
import { ChatInput } from '../chat-input/chat-input';
import { MessageThread } from '../message-thread/message-thread';

/** Default selection: empty. */
const DEFAULT_AGENT_ID = '';

const AUTO_AGENT: Agent = {
  id: 'auto',
  name: 'Auto',
  description:
    'Picks the best agent from your message (and Google / Asana availability).',
  enabled: true,
  disabled: false,
  slug: 'auto',
  icon: 'sparkles',
  sortOrder: -1000,
};

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'chat-layout',
  host: {
    class:
      'flex h-full min-h-0 flex-1 flex-col overflow-hidden',
  },
  imports: [
    DatePipe,
    RouterLink,
    RouterLinkActive,
    MatButtonModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MessageThread,
    MessageThreadSkeleton,
    ChatInput,
    ConversationListSkeleton,
  ],
  template: `
    <div class="flex h-full min-h-0 flex-1 flex-col overflow-hidden">
      @if (createError()) {
        <div
          class="mx-4 mt-3 flex flex-shrink-0 items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950 dark:text-red-300 sm:mx-6"
        >
          <mat-icon svgIcon="alert-circle" class="flex-shrink-0 text-base" />
          {{ createError() }}
        </div>
      }

      <div
        class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden md:flex-row"
      >
        <!-- Left: ChatGPT-style history (always visible on md+) -->
        <aside
          class="flex max-h-[40vh] min-h-0 shrink-0 flex-col border-b border-neutral-200 bg-neutral-50/90 dark:border-neutral-800 dark:bg-neutral-950/80 md:max-h-none md:w-64 md:border-b-0 md:border-r"
          aria-label="Conversations"
        >
          <div
            class="flex shrink-0 flex-col gap-2 border-b border-neutral-200 p-3 dark:border-neutral-800"
          >
            <a
              mat-flat-button
              color="primary"
              [routerLink]="['/admin/chats', 'new']"
              class="w-full !justify-center gap-2 ring-offset-neutral-50 dark:ring-offset-neutral-950"
              [class.ring-2]="composeNew()"
              [class.ring-primary-300]="composeNew()"
              [class.ring-offset-2]="composeNew()"
            >
              <mat-icon class="text-base" svgIcon="plus" />
              New chat
            </a>
            @if (conversations().length > 0) {
              <button
                mat-stroked-button
                color="warn"
                class="w-full !justify-center gap-2 mt-2"
                (click)="onDeleteAllConversationsClick($event)"
              >
                <mat-icon class="text-base" svgIcon="trash-2" />
                Delete all
              </button>
            }
          </div>

          <div class="flex min-h-0 min-w-0 flex-1 flex-col">
            <div class="min-h-0 flex-1 overflow-y-auto px-2 py-2 md:py-3">
              @if (conversationsLoading()) {
                <conversation-list-skeleton [rowCount]="8" />
              } @else if (conversations().length === 0) {
                <p
                  class="px-2 py-4 text-center text-xs leading-relaxed text-neutral-500 dark:text-neutral-400"
                >
                  No conversations yet. Start one with the button above.
                </p>
              } @else {
                <ul class="flex list-none flex-col gap-0.5 p-0">
                  @for (conv of conversationsSorted(); track conv.id) {
                    <li class="group relative">
                      <a
                        class="block rounded-lg py-2.5 pr-10 pl-3 text-left text-sm outline-none transition-colors hover:bg-neutral-200/80 focus-visible:ring-2 focus-visible:ring-neutral-400 dark:hover:bg-neutral-800/90 dark:focus-visible:ring-neutral-500"
                        [routerLink]="['/admin/chats', conv.id]"
                        routerLinkActive="bg-neutral-200 font-medium text-neutral-950 dark:bg-neutral-800 dark:text-neutral-50"
                        [routerLinkActiveOptions]="{ exact: true }"
                      >
                        <span class="line-clamp-2 text-[13px] leading-snug">{{
                          conv.title
                        }}</span>
                        <div class="mt-1 flex flex-wrap items-center gap-1.5">
                          @if (conv.agentId) {
                            <span
                              class="max-w-full truncate rounded bg-neutral-200/90 px-1.5 py-0.5 text-[10px] font-medium text-neutral-600 dark:bg-neutral-700/90 dark:text-neutral-300"
                            >
                              {{ agentName(conv.agentId) }}
                            </span>
                          }
                          <span class="text-[10px] text-neutral-400 tabular-nums">{{
                            conv.updatedAt | date: 'short'
                          }}</span>
                        </div>
                      </a>
                      <button
                        mat-icon-button
                        type="button"
                        class="absolute top-1 right-0.5 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100"
                        [attr.aria-label]="'Delete conversation ' + conv.title"
                        (click)="onDeleteConversationClick($event, conv)"
                      >
                        <mat-icon
                          class="text-base text-neutral-400"
                          svgIcon="trash-2"
                        />
                      </button>
                    </li>
                  }
                </ul>
              }
            </div>
            @if (showLoadMoreConversations()) {
              <div
                class="shrink-0 border-t border-neutral-200 px-2 py-2 dark:border-neutral-800"
              >
                <button
                  mat-stroked-button
                  type="button"
                  class="w-full"
                  (click)="loadMoreConversations()"
                  [disabled]="conversationsLoadingMore()"
                >
                  {{ conversationsLoadingMore() ? 'Loading…' : 'Load more' }}
                </button>
              </div>
            }
          </div>
        </aside>

        <!-- Main: empty state, new chat composer, or thread -->
        <section
          class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-white dark:bg-neutral-950"
        >
          @if (!composeNew() && !activeChatId()) {
            <div
              class="flex min-h-0 flex-1 flex-col items-center justify-center gap-4 px-6 py-12 text-center"
            >
              <mat-icon
                svgIcon="message-square"
                class="!h-14 !w-14 text-neutral-200 dark:text-neutral-700"
              />
              <div class="max-w-sm space-y-2">
                <p class="text-base font-medium text-neutral-800 dark:text-neutral-100">
                  Select a conversation
                </p>
                <p class="text-sm text-neutral-500 dark:text-neutral-400">
                  Pick a chat from the list or start a new conversation. Each item
                  shows which agent was used.
                </p>
              </div>
              <button
                mat-stroked-button
                type="button"
                (click)="goToCompose()"
              >
                New chat
              </button>
            </div>
          }

          @if (composeNew() || activeChatId()) {
            <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
              @if (creating()) {
                <div
                  class="flex flex-shrink-0 items-center gap-2 border-b border-neutral-200 px-4 py-2 text-xs text-neutral-600 dark:border-neutral-800 dark:text-neutral-300"
                  role="status"
                  aria-live="polite"
                >
                  <mat-progress-spinner diameter="16" mode="indeterminate" />
                  Creating conversation…
                </div>
              }

              <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
                @if (messagesLoading()) {
                  <message-thread-skeleton
                    class="min-h-0 flex-1 overflow-y-auto"
                  />
                } @else {
                  <message-thread
                    class="min-h-0 flex-1"
                    [messages]="messages()"
                    [pending]="pendingMessage()"
                  />
                }
              </div>

              <div
                class="sticky bottom-0 z-20 flex-shrink-0 border-t border-neutral-200 bg-white px-4 py-3 dark:border-neutral-800 dark:bg-neutral-950"
              >
                <chat-input
                  [agents]="agents()"
                  [agentsLoading]="agentsLoading()"
                  [(selectedAgentId)]="selectedAgentId"
                  [showClientPicker]="
                    selectedAgentId() === 'client_agent' ||
                    selectedAgentId() === 'auto'
                  "
                  [showCanvaConnect]="selectedAgentId() === 'canva'"
                  [canvaConnected]="canvaConnected()"
                  [canvaConnecting]="canvaConnecting()"
                  (connectCanva)="connectCanva()"
                  (disconnectCanva)="disconnectCanva()"
                  [clients]="clientsPicklist()"
                  [clientsLoading]="clientsLoading()"
                  [(selectedClientId)]="selectedClientId"
                  (send)="sendMessage($event)"
                  [disabled]="
                    isStreaming() ||
                    creating() ||
                    agentsLoading() ||
                    messagesLoading()
                  "
                />
              </div>
            </div>
          }
        </section>
      </div>
    </div>
  `,
})
export class ChatLayout implements OnInit {
  private chat = inject(ChatService);
  private stream = inject(StreamService);
  private canvaIntegration = inject(CanvaIntegrationService);
  private clientSvc = inject(ClientService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private destroyRef = inject(DestroyRef);
  private dialog = inject(MatDialog);

  constructor() {
    effect(() => {
      const aid = this.selectedAgentId();
      if (aid !== 'client_agent' && aid !== 'auto') {
        this.selectedClientId.set(null);
      }
    });
  }

  readonly conversations = signal<Conversation[]>([]);
  readonly agents = signal<Agent[]>([]);
  readonly messages = signal<Message[]>([]);
  readonly pendingMessage = signal<PendingMessage | null>(null);
  readonly isStreaming = signal(false);
  readonly selectedAgentId = signal(DEFAULT_AGENT_ID);
  readonly createError = signal<string | null>(null);
  /** True while POST /conversations runs (first message in compose flow). */
  readonly creating = signal(false);
  readonly conversationsLoading = signal(true);
  readonly conversationsLoadingMore = signal(false);
  readonly conversationsNextCursor = signal<string | null>(null);
  readonly agentsLoading = signal(true);
  readonly messagesLoading = signal(false);
  /** Optional scope for the Client agent (sent as ``selected_client_id``). */
  readonly selectedClientId = model<string | null>(null);
  readonly clientsPicklist = signal<{ id: string; name: string }[]>([]);
  readonly clientsLoading = signal(true);
  readonly canvaConnected = signal(false);
  readonly canvaConnecting = signal(false);
  readonly canvaOauthConfigured = signal(false);

  private conversationsListSub = Subscription.EMPTY;

  readonly showLoadMoreConversations = computed(
    () =>
      !this.conversationsLoading() &&
      this.conversations().length > 0 &&
      this.conversationsNextCursor() !== null,
  );

  readonly conversationId = toSignal(
    this.route.paramMap.pipe(map((p) => p.get('id'))),
    { initialValue: this.route.snapshot.paramMap.get('id') },
  );

  /** True on `/chats/new` (param id is the literal `new`). Same route as :id so navigation to a real id keeps this component alive. */
  readonly composeNew = computed(() => this.conversationId() === 'new');

  /** Real conversation id in the URL, or `null` on `/chats` or `/chats/new`. */
  readonly activeChatId = computed(() => {
    const raw = this.conversationId();
    return raw && raw !== 'new' ? raw : null;
  });

  /** Newest first — sidebar history order. */
  readonly conversationsSorted = computed(() =>
    [...this.conversations()].sort(
      (a, b) =>
        new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime(),
    ),
  );

  /** Avoid GET /messages overwriting optimistic first message after create + navigate. */
  private skipNextMessagesLoad = false;

  /** When composing a new chat, optional `?agent=sheets|asana|...` pre-selects that agent. */
  private tryApplyAgentFromQuery(): void {
    if (this.conversationId() !== 'new') return;
    const q = this.route.snapshot.queryParamMap.get('agent');
    if (!q?.trim()) return;
    const wanted = q.trim();
    const agent = this.agents().find((a) => a.id === wanted && !a.disabled);
    if (agent) {
      this.selectedAgentId.set(agent.id);
    }
  }

  ngOnInit(): void {
    this.destroyRef.onDestroy(() => this.conversationsListSub.unsubscribe());

    /*
    this.clientSvc
      .list({ limit: 50 })
      .pipe(finalize(() => this.clientsLoading.set(false)))
      .subscribe({
        next: (page) => {
          this.clientsPicklist.set(
            page.items.map((c) => ({ id: c.id, name: c.name })),
          );
        },
        error: () => this.clientsPicklist.set([]),
      });
    */
    this.clientsLoading.set(false);

    this.route.queryParamMap
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((params) => {
        this.tryApplyAgentFromQuery();
        if (params.get('canva_connected') === '1') {
          this.refreshCanvaStatus();
          void this.router.navigate([], {
            relativeTo: this.route,
            queryParams: { canva_connected: null, canva_error: null },
            queryParamsHandling: 'merge',
            replaceUrl: true,
          });
        }
        if (params.get('canva_error') === '1') {
          const detail = params.get('canva_error_msg');
          this.createError.set(
            detail
              ? `Canva connection failed: ${detail}`
              : 'Canva connection failed. Try again.',
          );
          void this.router.navigate([], {
            relativeTo: this.route,
            queryParams: { canva_error: null, canva_error_msg: null },
            queryParamsHandling: 'merge',
            replaceUrl: true,
          });
        }
      });

    this.refreshCanvaStatus();

    this.chat
      .getAgents()
      .pipe(finalize(() => this.agentsLoading.set(false)))
      .subscribe({
        next: (agents) => {
          const sorted = [...agents]
            .filter((a) => a.id !== 'auto' && a.id !== 'client_agent')
            .sort((a, b) => {
              const ao = a.sortOrder ?? 999;
              const bo = b.sortOrder ?? 999;
              if (ao !== bo) return ao - bo;
              return a.name.localeCompare(b.name);
            });
          const merged = sorted;
          this.agents.set(merged);
          const sel = this.selectedAgentId();
          const current = merged.find((a) => a.id === sel);
          if (!current || current.disabled) {
            this.selectedAgentId.set('');
          }
          this.tryApplyAgentFromQuery();
        },
        error: () => undefined,
      });

    this.loadConversationsPage(false);

    this.route.paramMap
      .pipe(
        map((params) => params.get('id')),
        switchMap((id) => {
          if (!id) {
            this.messagesLoading.set(false);
            this.messages.set([]);
            return EMPTY;
          }
          if (id === 'new') {
            this.messagesLoading.set(false);
            this.messages.set([]);
            return EMPTY;
          }
          // Restore agent immediately if conversations are already loaded
          // (handles navigation between existing conversations).
          this.restoreAgentForConversation(id, this.conversations());

          if (this.skipNextMessagesLoad) {
            this.skipNextMessagesLoad = false;
            return EMPTY;
          }
          this.messagesLoading.set(true);
          return this.chat.getMessages(id).pipe(
            tap((msgs) => this.messages.set(msgs)),
            catchError(() => {
              this.messages.set([]);
              return EMPTY;
            }),
            finalize(() => this.messagesLoading.set(false)),
          );
        }),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe({ error: () => undefined });
  }

  private loadConversationsPage(append: boolean, silentFirstPage = false): void {
    const cursor = append ? this.conversationsNextCursor() : null;
    if (append) {
      if (this.conversationsLoadingMore() || !cursor) {
        return;
      }
      this.conversationsLoadingMore.set(true);
    } else if (!silentFirstPage) {
      this.conversationsLoading.set(true);
    }
    this.conversationsListSub.unsubscribe();
    this.conversationsListSub = this.chat
      .getConversations({
        limit: 10,
        cursor: append ? cursor ?? undefined : undefined,
      })
      .subscribe({
        next: (page) => {
          if (append) {
            this.conversations.update((list) => [...list, ...page.items]);
          } else {
            this.conversations.set(page.items);
          }
          this.conversationsNextCursor.set(page.nextCursor);
          this.conversationsLoading.set(false);
          this.conversationsLoadingMore.set(false);
          const cid = this.conversationId();
          if (cid && cid !== 'new') {
            this.restoreAgentForConversation(cid, this.conversations());
          }
        },
        error: () => {
          this.conversationsLoading.set(false);
          this.conversationsLoadingMore.set(false);
        },
      });
  }

  loadMoreConversations(): void {
    this.loadConversationsPage(true);
  }

  /** Look up the conversation's saved agentId and select it, if valid and selectable. */
  private restoreAgentForConversation(id: string, convs: Conversation[]): void {
    const agentId = convs.find((c) => c.id === id)?.agentId;
    if (!agentId) return;
    const agent = this.agents().find((a) => a.id === agentId);
    if (!agent || agent.disabled) {
      this.selectedAgentId.set('');
      return;
    }
    this.selectedAgentId.set(agentId);
  }

  /** Resolve an agent's display name from its id. */
  agentName(agentId: string | null): string {
    if (!agentId) return '';
    return this.agents().find((a) => a.id === agentId)?.name ?? agentId;
  }

  goToCompose(): void {
    void this.router.navigate(['/admin/chats/new']);
  }

  deleteConversation(id: string): void {
    this.chat.deleteConversation(id).subscribe(() => {
      this.conversations.update((list) => list.filter((c) => c.id !== id));
      if (this.conversationId() === id) {
        void this.router.navigate(['/admin/chats']);
      }
    });
  }

  onDeleteConversationClick(event: Event, conv: Conversation): void {
    event.preventDefault();
    event.stopPropagation();
    const ref = this.dialog.open(ClientConfirmDialog, {
      width: '400px',
      data: {
        title: 'Delete conversation?',
        message: `Permanently delete "${conv.title}"? This cannot be undone.`,
        confirmLabel: 'Delete',
        destructive: true,
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) return;
      this.deleteConversation(conv.id);
    });
  }

  deleteAllConversations(): void {
    this.chat.deleteAllConversations().subscribe(() => {
      this.conversations.set([]);
      void this.router.navigate(['/admin/chats']);
    });
  }

  onDeleteAllConversationsClick(event: Event): void {
    event.preventDefault();
    event.stopPropagation();
    const ref = this.dialog.open(ClientConfirmDialog, {
      width: '400px',
      data: {
        title: 'Delete all conversations?',
        message: 'Permanently delete all your conversations? This cannot be undone.',
        confirmLabel: 'Delete All',
        destructive: true,
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) return;
      this.deleteAllConversations();
    });
  }


  refreshCanvaStatus(): void {
    this.canvaIntegration.getStatus().subscribe({
      next: (status) => {
        this.canvaConnected.set(status.connected);
        this.canvaOauthConfigured.set(status.oauth_configured);
      },
      error: () => {
        this.canvaConnected.set(false);
        this.canvaOauthConfigured.set(false);
      },
    });
  }

  connectCanva(): void {
    if (this.canvaConnecting()) return;
    this.canvaConnecting.set(true);
    this.createError.set(null);
    this.canvaIntegration.connectWithPopup().subscribe({
      next: () => {
        this.canvaConnecting.set(false);
        this.canvaConnected.set(true);
      },
      error: (err: Error) => {
        this.canvaConnecting.set(false);
        this.createError.set(err.message ?? 'Failed to connect Canva.');
      },
    });
  }

  disconnectCanva(): void {
    this.canvaIntegration.disconnect().subscribe({
      next: () => this.canvaConnected.set(false),
      error: () => this.createError.set('Failed to disconnect Canva.'),
    });
  }

  sendMessage(content: string): void {
    if (this.isStreaming() || this.creating()) return;

    // Route param `new` is truthy but not a real conversation id — must create first.
    const id = this.activeChatId();
    if (id) {
      this.dispatchStream(id, content);
      return;
    }

    if (!this.composeNew()) return;

    this.creating.set(true);
    this.createError.set(null);
    this.chat.createConversation().subscribe({
      next: (conv) => {
        this.creating.set(false);
        // Stamp the selected agent onto the new conversation optimistically
        this.conversations.update((list) => [
          { ...conv, agentId: this.selectedAgentId() },
          ...list,
        ]);
        this.skipNextMessagesLoad = true;
        this.dispatchStream(conv.id, content);
        void this.router.navigate(['/admin/chats', conv.id], {
          replaceUrl: true,
        });
      },
      error: () => {
        this.creating.set(false);
        this.createError.set(
          'Could not reach the API. Make sure the backend is running.',
        );
      },
    });
  }

  private dispatchStream(conversationId: string, content: string): void {
    const agentId = this.selectedAgentId();

    const userMsg: Message = {
      id: crypto.randomUUID(),
      conversationId,
      role: 'user',
      content,
      agentId: null,
      createdAt: new Date().toISOString(),
    };
    this.messages.update((list) => [...list, userMsg]);

    const pending: PendingMessage = {
      role: 'assistant',
      agentId,
      steps: [],
      content: null,
      isStreaming: true,
      error: null,
    };
    this.pendingMessage.set(pending);
    this.isStreaming.set(true);

    const clientCtx =
      agentId === 'client_agent' || agentId === 'auto'
        ? this.selectedClientId()
        : null;
    this.stream
      .sendMessage(conversationId, content, agentId, clientCtx)
      .subscribe({
        next: (event) => {
          if (event.type === 'meta') {
            this.pendingMessage.update((p) =>
              p ? { ...p, agentId: event.agent_id } : p,
            );
          } else if (event.type === 'step') {
            this.pendingMessage.update((p) =>
              p ? { ...p, steps: [...p.steps, event.label] } : p,
            );
          } else if (event.type === 'result') {
            this.pendingMessage.update((p) =>
              p ? { ...p, content: event.data as string | Record<string, unknown> } : p,
            );
          } else if (event.type === 'error') {
            this.pendingMessage.update((p) =>
              p ? { ...p, error: event.message, isStreaming: false } : p,
            );
          }
        },
        complete: () => this.finishStream(conversationId),
        error: () => {
          this.pendingMessage.update((p) =>
            p ? { ...p, error: 'Connection error.', isStreaming: false } : p,
          );
          this.isStreaming.set(false);
        },
      });
  }

  private finishStream(conversationId: string): void {
    const p = this.pendingMessage();
    if (p?.content !== null && p?.content !== undefined) {
      const committed: Message = {
        id: crypto.randomUUID(),
        conversationId,
        role: 'assistant',
        content: p.content,
        agentId: p.agentId,
        createdAt: new Date().toISOString(),
      };
      this.messages.update((list) => [...list, committed]);
    }
    this.pendingMessage.set(null);
    this.isStreaming.set(false);
    // Refresh first page so title + agent badge stay up to date (no sidebar skeleton)
    this.loadConversationsPage(false, true);
  }
}
