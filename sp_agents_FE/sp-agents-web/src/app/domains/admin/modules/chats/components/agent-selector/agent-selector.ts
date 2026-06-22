import { Component, input, model, ChangeDetectionStrategy } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import type { Agent } from '../../models/agent.model';

function isSelectable(agent: Agent): boolean {
  return agent.disabled !== true;
}

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'agent-selector',
  imports: [MatButtonModule, MatIconModule, MatMenuModule],
  template: `
    <button type="button" mat-stroked-button [matMenuTriggerFor]="agentMenu" class="gap-1">
      <span class="text-sm font-medium">{{ currentAgentName() }}</span>
      <mat-icon class="text-base" svgIcon="chevron-down" />
    </button>

    <mat-menu #agentMenu="matMenu">
      <div class="px-3 pt-1 pb-1 text-[11px] uppercase tracking-wide text-neutral-500">Auto</div>
      @for (agent of autoAgents(); track agent.id) {
        <button mat-menu-item type="button" [disabled]="agent.disabled === true" [class.font-semibold]="agent.id === selectedAgentId()" (click)="onPick(agent)">
          <span>{{ agent.name }}</span>
        </button>
      }
      <div class="px-3 pt-2 pb-1 text-[11px] uppercase tracking-wide text-neutral-500">Agents</div>
      @for (agent of orchestratorAgents(); track agent.id) {
        <button mat-menu-item type="button" [disabled]="agent.disabled === true" [class.font-semibold]="agent.id === selectedAgentId()" (click)="onPick(agent)">
          <span>{{ agent.name }}</span>
        </button>
      }
      <div class="px-3 pt-2 pb-1 text-[11px] uppercase tracking-wide text-neutral-500">Sub-agents</div>
      @for (agent of subAgents(); track agent.id) {
        <button mat-menu-item type="button" [disabled]="agent.disabled === true" [class.font-semibold]="agent.id === selectedAgentId()" (click)="onPick(agent)">
          <span>{{ agent.name }}</span>
        </button>
      }
    </mat-menu>
  `,
})
export class AgentSelector {
  readonly agents = input<Agent[]>([]);
  readonly selectedAgentId = model<string>('');

  protected onPick(agent: Agent): void {
    if (!isSelectable(agent)) return;
    this.selectedAgentId.set(agent.id);
  }

  readonly currentAgentName = () => {
    const id = this.selectedAgentId();
    return this.agents().find((a) => a.id === id)?.name ?? '--Select--';
  };

  readonly autoAgents = () => this.agents().filter((a) => a.id === 'auto');
  readonly orchestratorAgents = () =>
    this.agents().filter((a) => a.id !== 'auto' && a.type === 'orchestrator');
  readonly subAgents = () =>
    this.agents().filter((a) => a.id !== 'auto' && a.type !== 'orchestrator');
}
