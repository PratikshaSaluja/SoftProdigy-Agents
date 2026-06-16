import {
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { MatDialog } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import {
  ActivatedRoute,
  Router,
  RouterLink,
  RouterLinkActive,
} from '@angular/router';
import { map, Subscription } from 'rxjs';
import { ClientConfirmDialog } from '@/app/domains/admin/modules/clients/components/client-confirm-dialog/client-confirm-dialog';
import { ClientForm } from '@/app/domains/admin/modules/clients/components/client-form/client-form';
import ClientDetail from '@/app/domains/admin/modules/clients/features/client-detail';
import type { Client } from '@/app/domains/admin/modules/clients/models/client.model';
import { ClientService } from '@/app/domains/admin/modules/clients/services/client.service';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'client-layout',
  host: {
    class:
      'flex h-full min-h-0 flex-1 flex-col overflow-hidden',
  },
  imports: [
    RouterLink,
    RouterLinkActive,
    MatButtonModule,
    MatIconModule,
    ClientDetail,
  ],
  template: `
    <div class="flex h-full min-h-0 flex-1 flex-col overflow-hidden">
      <div
        class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden md:flex-row"
      >
        <!-- Left: client list -->
        <aside
          class="flex max-h-[40vh] min-h-0 shrink-0 flex-col border-b border-neutral-200 bg-neutral-50/90 dark:border-neutral-800 dark:bg-neutral-950/80 md:max-h-none md:w-64 md:border-b-0 md:border-r"
          aria-label="Clients"
        >
          <div
            class="flex shrink-0 flex-col gap-2 border-b border-neutral-200 p-3 dark:border-neutral-800"
          >
            <button
              mat-flat-button
              color="primary"
              type="button"
              class="w-full !justify-center gap-2 ring-offset-neutral-50 dark:ring-offset-neutral-950"
              (click)="openCreate()"
            >
              <mat-icon class="text-base" svgIcon="plus" />
              New client
            </button>
          </div>

          <div class="flex min-h-0 min-w-0 flex-1 flex-col">
            <div class="min-h-0 flex-1 overflow-y-auto px-2 py-2 md:py-3">
              @if (clientsLoading()) {
                <ul class="flex list-none flex-col gap-2 p-0">
                  @for (i of [1, 2, 3, 4, 5, 6]; track i) {
                    <li
                      class="h-14 animate-pulse rounded-lg bg-neutral-200/70 dark:bg-neutral-800/80"
                    ></li>
                  }
                </ul>
              } @else if (clients().length === 0) {
                <p
                  class="px-2 py-4 text-center text-xs leading-relaxed text-neutral-500 dark:text-neutral-400"
                >
                  No clients yet. Create one with the button above.
                </p>
              } @else {
                <ul class="flex list-none flex-col gap-0.5 p-0">
                  @for (c of clients(); track c.id) {
                    <li class="group relative">
                      <a
                        class="block rounded-lg py-2.5 pr-10 pl-3 text-left text-sm outline-none transition-colors hover:bg-neutral-200/80 focus-visible:ring-2 focus-visible:ring-neutral-400 dark:hover:bg-neutral-800/90 dark:focus-visible:ring-neutral-500"
                        [routerLink]="['/admin/clients', c.id]"
                        routerLinkActive="bg-neutral-200 font-medium text-neutral-950 dark:bg-neutral-800 dark:text-neutral-50"
                        [routerLinkActiveOptions]="{ exact: true }"
                      >
                        <span class="line-clamp-2 text-[13px] leading-snug">{{
                          c.name
                        }}</span>
                        <div class="mt-1 text-[11px] text-neutral-500 dark:text-neutral-400">
                          {{ c.industry ?? 'No industry' }}
                        </div>
                      </a>
                      <button
                        mat-icon-button
                        type="button"
                        class="absolute top-1 right-0.5 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100"
                        [attr.aria-label]="'Delete client ' + c.name"
                        (click)="onDeleteClientClick($event, c)"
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
            @if (showLoadMoreClients()) {
              <div
                class="shrink-0 border-t border-neutral-200 px-2 py-2 dark:border-neutral-800"
              >
                <button
                  mat-stroked-button
                  type="button"
                  class="w-full"
                  (click)="loadMoreClients()"
                  [disabled]="clientsLoadingMore()"
                >
                  {{ clientsLoadingMore() ? 'Loading…' : 'Load more' }}
                </button>
              </div>
            }
          </div>
        </aside>

        <!-- Right: empty state or detail -->
        <section
          class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-white dark:bg-neutral-950"
        >
          @if (!activeClientId()) {
            <div
              class="flex min-h-0 flex-1 flex-col items-center justify-center gap-4 px-6 py-12 text-center"
            >
              <mat-icon
                svgIcon="users"
                class="!h-14 !w-14 text-neutral-200 dark:text-neutral-700"
              />
              <div class="max-w-sm space-y-2">
                <p class="text-base font-medium text-neutral-800 dark:text-neutral-100">
                  Select a client
                </p>
                <p class="text-sm text-neutral-500 dark:text-neutral-400">
                  Choose a client from the list or create a new one. Details and
                  memories open here.
                </p>
              </div>
              <button
                mat-stroked-button
                type="button"
                (click)="openCreate()"
              >
                New client
              </button>
            </div>
          } @else {
            <div class="min-h-0 flex-1 overflow-y-auto">
              <client-detail
                [id]="activeClientId()!"
                (clientUpdated)="onClientUpdated($event)"
              />
            </div>
          }
        </section>
      </div>
    </div>
  `,
})
export class ClientLayout implements OnInit {
  private svc = inject(ClientService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private dialog = inject(MatDialog);
  private destroyRef = inject(DestroyRef);
  private clientsListSub = Subscription.EMPTY;

  readonly clients = signal<Client[]>([]);
  readonly clientsLoading = signal(true);
  readonly clientsLoadingMore = signal(false);
  readonly clientsNextCursor = signal<string | null>(null);

  readonly showLoadMoreClients = computed(
    () =>
      !this.clientsLoading() &&
      this.clients().length > 0 &&
      this.clientsNextCursor() !== null,
  );

  private readonly paramId = toSignal(
    this.route.paramMap.pipe(map((p) => p.get('id'))),
    { initialValue: this.route.snapshot.paramMap.get('id') },
  );

  /** Real client id in the URL, or `null` on `/admin/clients`. */
  readonly activeClientId = computed(() => {
    const raw = this.paramId();
    return raw?.trim() ? raw.trim() : null;
  });

  ngOnInit(): void {
    this.destroyRef.onDestroy(() => this.clientsListSub.unsubscribe());
    this.loadClientsPage(false);
  }

  private loadClientsPage(append: boolean): void {
    const cursor = append ? this.clientsNextCursor() : null;
    if (append) {
      if (this.clientsLoadingMore() || !cursor) {
        return;
      }
      this.clientsLoadingMore.set(true);
    } else {
      this.clientsLoading.set(true);
    }
    this.clientsListSub.unsubscribe();
    this.clientsListSub = this.svc
      .list({ limit: 10, cursor: append ? cursor ?? undefined : undefined })
      .subscribe({
        next: (page) => {
          if (append) {
            this.clients.update((list) => [...list, ...page.items]);
          } else {
            this.clients.set(page.items);
          }
          this.clientsNextCursor.set(page.nextCursor);
          this.clientsLoading.set(false);
          this.clientsLoadingMore.set(false);
        },
        error: () => {
          this.clientsLoading.set(false);
          this.clientsLoadingMore.set(false);
        },
      });
  }

  loadMoreClients(): void {
    this.loadClientsPage(true);
  }

  onClientUpdated(client: Client): void {
    this.clients.update((list) =>
      list.map((c) => (c.id === client.id ? client : c)),
    );
  }

  onDeleteClientClick(event: Event, client: Client): void {
    event.preventDefault();
    event.stopPropagation();
    const ref = this.dialog.open(ClientConfirmDialog, {
      width: '400px',
      data: {
        title: 'Delete client?',
        message: `Permanently delete "${client.name}"? This cannot be undone.`,
        confirmLabel: 'Delete',
        destructive: true,
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) return;
      this.svc.delete(client.id).subscribe({
        next: () => {
          this.clients.update((list) => list.filter((x) => x.id !== client.id));
          if (this.activeClientId() === client.id) {
            void this.router.navigate(['/admin/clients']);
          }
        },
        error: () => undefined,
      });
    });
  }

  openCreate(): void {
    const ref = this.dialog.open(ClientForm, { width: '480px' });
    ref.componentInstance.saved.subscribe((payload: Record<string, unknown>) => {
      this.svc
        .create(payload as Parameters<ClientService['create']>[0])
        .subscribe((client) => {
          this.clients.update((list) => [client, ...list]);
          ref.close();
          void this.router.navigate(['/admin/clients', client.id]);
        });
    });
    ref.componentInstance.cancelled.subscribe(() => ref.close());
  }
}
