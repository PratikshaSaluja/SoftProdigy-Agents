import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { CustomNodeComponent, HandleComponent, SelectableDirective } from 'ngx-vflow';
import type { WorkflowNodeStatus } from '../../models/workflow.model';
import { WorkflowSelectionService } from '../../services/workflow-selection.service';

export type SubAgentNodeData = {
  label: string;
  subAgentId: string;
  role: string;
  status: WorkflowNodeStatus;
};

@Component({
  selector: 'workflow-sub-agent-node',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [HandleComponent, SelectableDirective, MatProgressSpinnerModule],
  template: `
    <div
      selectable
      class="relative w-[220px] cursor-pointer rounded-lg border-2 bg-white px-4 py-3 shadow-md transition-shadow dark:bg-neutral-900"
      (click)="onSelect()"
      [class.border-sky-500]="selected() && data()?.status === 'idle'"
      [class.border-neutral-200]="!selected() && data()?.status === 'idle'"
      [class.dark:border-neutral-700]="!selected() && data()?.status === 'idle'"
      [class.border-sky-500]="data()?.status === 'running'"
      [class.bg-sky-50]="data()?.status === 'running'"
      [class.dark:bg-sky-950/40]="data()?.status === 'running'"
      [class.shadow-lg]="data()?.status === 'running'"
      [class.ring-2]="data()?.status === 'running'"
      [class.ring-sky-400]="data()?.status === 'running'"
      [class.animate-pulse]="data()?.status === 'running'"
      [class.border-emerald-500]="data()?.status === 'done'"
      [class.bg-emerald-50]="data()?.status === 'done'"
      [class.dark:bg-emerald-950/30]="data()?.status === 'done'"
      [class.border-red-500]="data()?.status === 'error'"
      [class.bg-red-50]="data()?.status === 'error'"
      [class.dark:bg-red-950/30]="data()?.status === 'error'"
      [class.border-amber-500]="data()?.status === 'cancelled'"
      [class.bg-amber-50]="data()?.status === 'cancelled'"
      [class.dark:bg-amber-950/30]="data()?.status === 'cancelled'"
    >
      <handle type="target" position="left" />
      @if (data()?.status === 'running') {
        <div class="absolute -right-2 -top-2 flex h-6 w-6 items-center justify-center rounded-full bg-sky-500 shadow">
          <mat-progress-spinner mode="indeterminate" diameter="14" color="accent" />
        </div>
      }
      <div class="text-[10px] font-semibold uppercase tracking-wide text-sky-600 dark:text-sky-400">
        Sub-agent
      </div>
      <div class="mt-1 truncate text-sm font-medium text-neutral-900 dark:text-neutral-100">
        {{ data()?.label || data()?.subAgentId }}
      </div>
      @if (data()?.role) {
        <div class="mt-1 line-clamp-2 text-xs text-neutral-500">{{ data()?.role }}</div>
      }
      @if (data()?.status && data()?.status !== 'idle') {
        <div
          class="mt-2 inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide"
          [class.bg-sky-100]="data()?.status === 'running'"
          [class.text-sky-700]="data()?.status === 'running'"
          [class.dark:bg-sky-900]="data()?.status === 'running'"
          [class.dark:text-sky-200]="data()?.status === 'running'"
          [class.bg-emerald-100]="data()?.status === 'done'"
          [class.text-emerald-700]="data()?.status === 'done'"
          [class.dark:bg-emerald-900]="data()?.status === 'done'"
          [class.dark:text-emerald-200]="data()?.status === 'done'"
          [class.bg-red-100]="data()?.status === 'error'"
          [class.text-red-700]="data()?.status === 'error'"
          [class.dark:bg-red-900]="data()?.status === 'error'"
          [class.dark:text-red-200]="data()?.status === 'error'"
          [class.bg-amber-100]="data()?.status === 'cancelled'"
          [class.text-amber-700]="data()?.status === 'cancelled'"
          [class.dark:bg-amber-900]="data()?.status === 'cancelled'"
          [class.dark:text-amber-200]="data()?.status === 'cancelled'"
        >
          {{ statusLabel() }}
        </div>
      }
      <handle type="source" position="right" />
    </div>
  `,
})
export class SubAgentNodeComponent extends CustomNodeComponent<SubAgentNodeData> {
  private selection = inject(WorkflowSelectionService);

  statusLabel(): string {
    const status = this.data()?.status;
    if (status === 'running') return 'Running';
    if (status === 'done') return 'Done';
    if (status === 'error') return 'Error';
    if (status === 'cancelled') return 'Stopped';
    return '';
  }

  onSelect(): void {
    this.selection.select(this.node().id);
  }
}
