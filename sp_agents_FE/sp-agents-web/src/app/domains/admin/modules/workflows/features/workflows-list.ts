import { ChangeDetectionStrategy, Component, inject, OnInit, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { Router, RouterLink } from '@angular/router';
import type { Workflow } from '../models/workflow.model';
import { WorkflowService } from '../services/workflow.service';

@Component({
  selector: 'workflows-list',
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
          Build deterministic sub-agent pipelines with a visual workflow editor.
        </p>
        <a
          mat-flat-button
          color="primary"
          routerLink="create"
          class="shrink-0 gap-2 self-start sm:self-auto"
        >
          <mat-icon class="icon-size-4" svgIcon="plus-circle" />
          Create workflow
        </a>
      </div>

      @if (loadError()) {
        <p class="text-sm text-red-600 dark:text-red-400">{{ loadError() }}</p>
      } @else if (loading()) {
        <div class="flex justify-center py-16">
          <mat-progress-spinner mode="indeterminate" diameter="40" />
        </div>
      } @else if (workflows().length === 0) {
        <mat-card appearance="outlined" class="p-8 text-center text-neutral-500">
          No workflows yet. Create one to get started.
        </mat-card>
      } @else {
        <div class="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3">
          @for (workflow of workflows(); track workflow.id) {
            <mat-card appearance="outlined" class="flex h-full flex-col overflow-hidden transition-shadow hover:shadow-md">
              <div class="flex flex-auto flex-col gap-3 p-5">
                <a class="flex min-w-0 flex-1 gap-3 no-underline" [routerLink]="[workflow.slug]">
                  <div class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-violet-50 dark:bg-violet-950/40">
                    <mat-icon class="icon-size-5 text-violet-600 dark:text-violet-400" svgIcon="git-branch" />
                  </div>
                  <div class="min-w-0 flex-auto">
                    <div class="font-semibold tracking-tight text-neutral-900 dark:text-neutral-100">
                      {{ workflow.name }}
                    </div>
                    <div class="text-sm text-neutral-500">{{ workflow.description || 'No description' }}</div>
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
export default class WorkflowsList implements OnInit {
  private workflowService = inject(WorkflowService);
  private router = inject(Router);

  workflows = signal<Workflow[]>([]);
  loading = signal(true);
  loadError = signal<string | null>(null);

  ngOnInit(): void {
    this.workflowService.list().subscribe({
      next: (rows) => {
        this.workflows.set(rows);
        this.loading.set(false);
      },
      error: (err: Error) => {
        this.loadError.set(err.message ?? 'Failed to load workflows');
        this.loading.set(false);
      },
    });
  }
}
