import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { OrchestratorAgentService } from '../services/orchestrator-agent.service';

@Component({
  selector: 'orchestrator-agent-detail',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatCardModule, MatButtonModule, MatIconModule],
  template: `
    <div class="@container mx-auto flex w-full max-w-4xl flex-auto flex-col gap-6 px-6 pt-2 pb-10 lg:p-10 lg:pb-12 lg:pt-8">
      <a class="inline-flex items-center gap-1 text-sm text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100" routerLink="/admin/agents">
        <mat-icon class="icon-size-4" svgIcon="arrow-left" />
        All agents
      </a>

      @if (error()) {
        <p class="text-sm text-red-600 dark:text-red-400">{{ error() }}</p>
      } @else if (agent()) {
        <mat-card appearance="outlined" class="p-5">
          <div class="flex flex-col gap-2">
            <h2 class="text-2xl font-semibold">{{ agent()!.name }}</h2>
            <p class="text-neutral-500">{{ agent()!.description }}</p>
            <p class="text-sm text-neutral-500">
              Model: {{ agent()!.config.chatModelProvider }} · {{ agent()!.config.modelName }}
            </p>
            <p class="text-sm text-neutral-500">
              Sub-agents: {{ agent()!.subAgentIds.join(', ') }}
            </p>
            <a mat-flat-button color="primary" [routerLink]="['/admin/chats/new']" [queryParams]="{ agent: 'orch:' + agent()!.id }" class="w-fit">
              Test in Chats
            </a>
          </div>
        </mat-card>
      }
    </div>
  `,
})
export default class OrchestratorAgentDetail {
  private route = inject(ActivatedRoute);
  private svc = inject(OrchestratorAgentService);
  protected readonly agent = signal<{
    id: string;
    name: string;
    description: string;
    subAgentIds: string[];
    config: { chatModelProvider: string; modelName: string };
  } | null>(null);
  protected readonly error = signal<string | null>(null);

  constructor() {
    const slug = String(this.route.snapshot.paramMap.get('slug') ?? '');
    this.svc.getBySlug(slug).subscribe({
      next: (row) => this.agent.set(row),
      error: () => this.error.set('Agent not found.'),
    });
  }
}
