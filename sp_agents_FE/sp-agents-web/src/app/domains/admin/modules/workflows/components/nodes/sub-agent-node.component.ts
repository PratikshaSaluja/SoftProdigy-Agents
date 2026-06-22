import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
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
  imports: [HandleComponent, SelectableDirective],
  template: `
    <div
      selectable
      class="w-[220px] cursor-pointer rounded-lg border-2 bg-white px-4 py-3 shadow-md dark:bg-neutral-900"
      (click)="onSelect()"
      [class.border-sky-500]="selected()"
      [class.border-neutral-200]="!selected()"
      [class.dark:border-neutral-700]="!selected()"
      [class.ring-2]="data()?.status === 'running'"
      [class.ring-sky-400]="data()?.status === 'running'"
      [class.border-emerald-500]="data()?.status === 'done'"
      [class.border-red-500]="data()?.status === 'error'"
    >
      <handle type="target" position="left" />
      <div class="text-[10px] font-semibold uppercase tracking-wide text-sky-600 dark:text-sky-400">
        Sub-agent
      </div>
      <div class="mt-1 truncate text-sm font-medium text-neutral-900 dark:text-neutral-100">
        {{ data()?.label || data()?.subAgentId }}
      </div>
      @if (data()?.role) {
        <div class="mt-1 line-clamp-2 text-xs text-neutral-500">{{ data()?.role }}</div>
      }
      <handle type="source" position="right" />
    </div>
  `,
})
export class SubAgentNodeComponent extends CustomNodeComponent<SubAgentNodeData> {
  private selection = inject(WorkflowSelectionService);

  onSelect(): void {
    this.selection.select(this.node().id);
  }
}
