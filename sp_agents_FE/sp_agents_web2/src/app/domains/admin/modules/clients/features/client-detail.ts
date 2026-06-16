import {
  ChangeDetectionStrategy,
  Component,
  inject,
  input,
  output,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatTabsModule } from '@angular/material/tabs';
import { catchError, EMPTY, map, of, switchMap } from 'rxjs';
import { ClientConfirmDialog } from '../components/client-confirm-dialog/client-confirm-dialog';
import { ClientForm } from '../components/client-form/client-form';
import { MemoryAddDialog } from '../components/memory-add-dialog/memory-add-dialog';
import { MemoryTimeline } from '../components/memory-timeline/memory-timeline';
import { ClientService } from '../services/client.service';
import type { Client } from '../models/client.model';
import type { Memory } from '../models/memory.model';

@Component({
  selector: 'client-detail',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatButtonModule, MatIconModule, MatTabsModule, MemoryTimeline],
  template: `
    <div class="p-6">
      @if (loading()) {
        <div class="h-10 w-48 animate-pulse rounded bg-neutral-100 dark:bg-neutral-800"></div>
      } @else if (client()) {
        <div
          class="mb-6 flex flex-col gap-3 border-b border-neutral-200 pb-6 dark:border-neutral-800"
        >
          <div class="flex items-start justify-between gap-3">
            <div class="flex min-w-0 items-center gap-0.5">
              <h1 class="min-w-0 truncate text-2xl font-bold">{{ client()!.name }}</h1>
              <button
                mat-icon-button
                type="button"
                (click)="openEdit()"
                aria-label="Edit client"
                class="shrink-0 text-neutral-500 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100"
              >
                <mat-icon class="!h-5 !w-5" svgIcon="pencil" />
              </button>
            </div>
            <span
              class="inline-flex shrink-0 rounded-full border px-3 py-1 text-sm font-semibold"
              [class]="statusClass()"
            >
              {{ client()!.status }}
            </span>
          </div>
          <p class="text-sm text-neutral-500 dark:text-neutral-400">
            {{ client()!.industry ?? 'No industry' }}
            @if (client()!.accountManager) {
              · {{ client()!.accountManager }}
            }
          </p>
        </div>

        <!-- Tabs -->
        <mat-tab-group>
          <mat-tab label="Memory">
            <div class="flex flex-col gap-4 pt-6">
              <div class="flex flex-wrap items-center justify-between gap-3">
                <h2 class="text-base font-semibold text-neutral-800 dark:text-neutral-200">
                  Timeline
                </h2>
                <button
                  mat-stroked-button
                  type="button"
                  (click)="openAddMemory()"
                  [disabled]="!client()"
                >
                  Add memory
                </button>
              </div>
              <memory-timeline
                [memories]="memories()"
                (deleteRequested)="onDeleteMemory($event)"
              />
            </div>
          </mat-tab>
          <mat-tab label="Integrations">
            <div class="pt-6">
              <p class="text-sm text-neutral-500 dark:text-neutral-400">
                Integration configuration coming in the next build.
              </p>
            </div>
          </mat-tab>
        </mat-tab-group>
      } @else {
        <p class="text-neutral-400">Client not found.</p>
      }
    </div>
  `,
})
export default class ClientDetail {
  id = input.required<string>();

  clientUpdated = output<Client>();

  private svc = inject(ClientService);
  private dialog = inject(MatDialog);

  client = signal<Client | null>(null);
  memories = signal<Memory[]>([]);
  loading = signal(true);

  constructor() {
    toObservable(this.id)
      .pipe(
        takeUntilDestroyed(),
        switchMap((id) => {
          this.loading.set(true);
          this.client.set(null);
          this.memories.set([]);
          return this.svc.get(id).pipe(
            switchMap((client) =>
              this.svc.listMemories(client.id).pipe(
                map((mems) => ({ client, mems })),
                catchError(() => of({ client, mems: [] as Memory[] })),
              ),
            ),
            catchError(() => {
              this.loading.set(false);
              return EMPTY;
            }),
          );
        }),
      )
      .subscribe({
        next: ({ client, mems }) => {
          this.client.set(client);
          this.memories.set(mems);
          this.loading.set(false);
        },
      });
  }

  onDeleteMemory(memory: Memory): void {
    const c = this.client();
    if (!c || memory.clientId !== c.id) return;
    const oneLine = memory.content.replace(/\s+/g, ' ').trim();
    const preview =
      oneLine.length > 160 ? `${oneLine.slice(0, 160)}…` : oneLine;
    const ref = this.dialog.open(ClientConfirmDialog, {
      width: '420px',
      data: {
        title: 'Delete memory?',
        message: `This removes the memory from the timeline and search. This cannot be undone.\n\n“${preview}”`,
        confirmLabel: 'Delete',
        destructive: true,
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) return;
      this.svc.deleteMemory(c.id, memory.id).subscribe({
        next: () => {
          this.memories.update((list) => list.filter((m) => m.id !== memory.id));
        },
        error: () => undefined,
      });
    });
  }

  openAddMemory(): void {
    const c = this.client();
    if (!c) return;
    this.dialog
      .open(MemoryAddDialog, {
        width: '520px',
        maxWidth: '95vw',
        data: { clientId: c.id },
      })
      .afterClosed()
      .subscribe((memory: Memory | null | undefined) => {
        if (memory) {
          this.memories.update((list) => [memory, ...list]);
        }
      });
  }

  openEdit(): void {
    const c = this.client();
    if (!c) return;
    const ref = this.dialog.open(ClientForm, {
      width: '480px',
      data: { client: c },
    });
    ref.componentInstance.saved.subscribe((payload: Record<string, unknown>) => {
      this.svc
        .update(c.id, payload as Parameters<ClientService['update']>[1])
        .subscribe({
          next: (updated) => {
            this.client.set(updated);
            this.clientUpdated.emit(updated);
            ref.close();
          },
          error: () => ref.close(),
        });
    });
    ref.componentInstance.cancelled.subscribe(() => ref.close());
  }

  statusClass(): string {
    const map: Record<string, string> = {
      'active': 'border-green-300 bg-green-50 text-green-700 dark:border-green-700 dark:bg-green-950 dark:text-green-400',
      'at-risk': 'border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-400',
      'churned': 'border-red-300 bg-red-50 text-red-700 dark:border-red-700 dark:bg-red-950 dark:text-red-400',
    };
    return map[this.client()?.status ?? 'active'] ?? map['active'];
  }
}
