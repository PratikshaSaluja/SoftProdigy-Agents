import { ChangeDetectionStrategy, Component, inject, OnInit, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { Router, RouterLink } from '@angular/router';
import { CreateOrchestratorAgentDialog } from '../components/create-orchestrator-agent-dialog/create-orchestrator-agent-dialog';
import type { OrchestratorAgent } from '../models/orchestrator-agent.model';
import { OrchestratorAgentService } from '../services/orchestrator-agent.service';

@Component({
  selector: 'orchestrator-agents-list',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatIconModule,
    MatProgressSpinnerModule,
  ],
  template: `
    <div class="@container mx-auto flex w-full max-w-7xl flex-auto flex-col gap-4 px-6 pt-2 pb-10 sm:gap-6 lg:p-10 lg:pb-12 lg:pt-8">
      <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p class="text-neutral-500">
          Create and manage parent agents that orchestrate multiple sub-agents.
        </p>
        <button
          mat-flat-button
          color="primary"
          type="button"
          class="shrink-0 gap-2 self-start sm:self-auto"
          (click)="openCreate()"
        >
          <mat-icon class="icon-size-4" svgIcon="plus-circle" />
          Create agent
        </button>
      </div>

      @if (loadError()) {
        <p class="text-sm text-red-600 dark:text-red-400">{{ loadError() }}</p>
      } @else if (loading()) {
        <div class="flex justify-center py-16">
          <mat-progress-spinner mode="indeterminate" diameter="40" />
        </div>
      } @else {
        <div class="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3">
          @for (agent of agents(); track agent.id) {
            <mat-card appearance="outlined" class="flex h-full flex-col overflow-hidden transition-shadow hover:shadow-md">
              <div class="flex flex-auto flex-col gap-3 p-5">
                <a class="flex min-w-0 flex-1 gap-3 no-underline" [routerLink]="[agent.slug]">
                  <div class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-neutral-100 dark:bg-white/10">
                    <mat-icon class="icon-size-5 text-neutral-600 dark:text-neutral-300" svgIcon="bot" />
                  </div>
                  <div class="min-w-0 flex-auto">
                    <div class="font-semibold tracking-tight text-neutral-900 dark:text-neutral-100">
                      {{ agent.name }}
                    </div>
                    <div class="text-sm text-neutral-500">{{ agent.description }}</div>
                  </div>
                </a>
              </div>
            </mat-card>
          }
        </div>
      }
    </div>
  `,
})
export default class OrchestratorAgentsList implements OnInit {
  private svc = inject(OrchestratorAgentService);
  private dialog = inject(MatDialog);
  private router = inject(Router);

  protected readonly agents = signal<OrchestratorAgent[]>([]);
  protected readonly loading = signal(true);
  protected readonly loadError = signal<string | null>(null);

  ngOnInit(): void {
    this.loadAgents();
  }

  protected openCreate(): void {
    this.dialog
      .open(CreateOrchestratorAgentDialog, {
        width: '560px',
        maxWidth: '95vw',
        maxHeight: '90vh',
        autoFocus: 'first-tabbable',
      })
      .afterClosed()
      .subscribe((created) => {
        if (!created) return;
        this.agents.update((list) => [created, ...list]);
        void this.router.navigate(['/admin/agents', created.slug]);
      });
  }

  private loadAgents(): void {
    this.svc.list().subscribe({
      next: (rows) => {
        this.agents.set(rows);
        this.loading.set(false);
      },
      error: () => {
        this.loadError.set('Could not load agents.');
        this.loading.set(false);
      },
    });
  }
}
