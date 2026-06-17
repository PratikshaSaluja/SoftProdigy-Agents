import {
  ChangeDetectionStrategy,
  Component,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { MatCard } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSlideToggleChange, MatSlideToggleModule } from '@angular/material/slide-toggle';
import { RouterLink } from '@angular/router';
import type { Agent } from '@/app/domains/admin/modules/chats/models/agent.model';
import { ChatService } from '@/app/domains/admin/modules/chats/services/chat.service';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'agents-list',
  imports: [
    RouterLink,
    MatCard,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSlideToggleModule,
  ],
  template: `
    <div
      class="@container mx-auto flex w-full max-w-7xl flex-auto flex-col gap-4 px-6 pt-2 pb-10 sm:gap-6 lg:p-10 lg:pb-12 lg:pt-8"
    >
      <p class="text-neutral-500">
        Browse sub-agents and use the toggle to enable or disable them in Chats (stored in
        Firestore <code class="text-sm">agents</code>).
      </p>

      @if (toggleError()) {
        <p class="text-sm text-red-600 dark:text-red-400" role="alert">
          {{ toggleError() }}
        </p>
      }

      @if (loadError()) {
        <p class="text-sm text-red-600 dark:text-red-400">{{ loadError() }}</p>
      } @else if (loading()) {
        <div class="flex justify-center py-16">
          <mat-progress-spinner mode="indeterminate" diameter="40" />
        </div>
      } @else {
        <div class="flex w-full flex-col gap-3">
          @for (agent of agents(); track agent.id) {
            <mat-card
              appearance="outlined"
              class="w-full transition-shadow hover:shadow-md"
            >
              <div class="flex w-full items-center gap-4 p-4 sm:p-5">
                <a
                  class="flex min-w-0 flex-1 items-center gap-4 no-underline"
                  [routerLink]="[agent.slug ?? agent.id]"
                  [class.opacity-70]="agent.disabled"
                >
                  <div
                    class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-neutral-100 dark:bg-white/10"
                  >
                    <mat-icon
                      class="icon-size-5 text-neutral-600 dark:text-neutral-300"
                      [svgIcon]="agent.icon || 'layout-grid'"
                    />
                  </div>
                  <div class="min-w-0 flex-1">
                    <div class="font-semibold tracking-tight text-neutral-900 dark:text-neutral-100">
                      {{ agent.name }}
                      @if (agent.disabled) {
                        <span class="ml-2 text-xs font-normal text-neutral-400">
                          (disabled)
                        </span>
                      }
                    </div>
                    <p class="mt-0.5 text-sm text-neutral-500">
                      {{ agent.description }}
                    </p>
                    @if (agent.config?.modelName) {
                      <p class="mt-1 text-xs text-neutral-400">
                        {{ agent.config?.chatModelProvider }} ·
                        {{ agent.config?.modelName }}
                      </p>
                    }
                  </div>
                </a>
                <mat-slide-toggle
                  class="shrink-0"
                  [checked]="agent.enabled !== false"
                  [disabled]="togglingId() === agent.id"
                  [attr.aria-label]="
                    (agent.enabled !== false ? 'Disable' : 'Enable') + ' ' + agent.name
                  "
                  (click)="$event.stopPropagation()"
                  (change)="onEnabledChange(agent, $event)"
                />
              </div>
            </mat-card>
          }
        </div>
      }
    </div>
  `,
})
export default class AgentsList implements OnInit {
  private chat = inject(ChatService);

  protected readonly agents = signal<Agent[]>([]);
  protected readonly loading = signal(true);
  protected readonly loadError = signal<string | null>(null);
  protected readonly togglingId = signal<string | null>(null);
  protected readonly toggleError = signal<string | null>(null);

  ngOnInit(): void {
    this.chat.getAgents().subscribe({
      next: (rows) => {
        this.agents.set(rows.filter((a) => a.type !== 'orchestrator'));
        this.loading.set(false);
      },
      error: () => {
        this.loadError.set('Could not load sub-agents. Check the API and Firestore seed.');
        this.loading.set(false);
      },
    });
  }

  protected onEnabledChange(agent: Agent, event: MatSlideToggleChange): void {
    const enabled = event.checked;
    const previousEnabled = agent.enabled !== false;
    if (enabled === previousEnabled) {
      return;
    }
    this.toggleError.set(null);
    this.togglingId.set(agent.id);
    this.chat.setAgentEnabled(agent.id, enabled).subscribe({
      next: (updated) => {
        this.agents.update((list) =>
          list.map((a) => (a.id === updated.id ? updated : a)),
        );
        this.togglingId.set(null);
      },
      error: () => {
        this.toggleError.set(`Could not update “${agent.name}”. Try again.`);
        this.agents.update((list) =>
          list.map((a) =>
            a.id === agent.id
              ? {
                  ...a,
                  enabled: previousEnabled,
                  disabled: !previousEnabled,
                }
              : a,
          ),
        );
        event.source.checked = previousEnabled;
        this.togglingId.set(null);
      },
    });
  }
}
