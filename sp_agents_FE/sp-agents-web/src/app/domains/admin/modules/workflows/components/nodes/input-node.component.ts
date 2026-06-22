import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { CustomNodeComponent, HandleComponent, SelectableDirective } from 'ngx-vflow';
import type { WorkflowNodeStatus } from '../../models/workflow.model';
import { WorkflowSelectionService } from '../../services/workflow-selection.service';

export type InputNodeData = {
  label: string;
  status: WorkflowNodeStatus;
};

@Component({
  selector: 'workflow-input-node',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [HandleComponent, SelectableDirective],
  template: `
    <div
      selectable
      class="w-[220px] cursor-pointer rounded-lg border-2 bg-white px-4 py-3 shadow-md dark:bg-neutral-900"
      (click)="onSelect()"
      [class.border-violet-500]="selected()"
      [class.border-neutral-200]="!selected()"
      [class.dark:border-neutral-700]="!selected()"
      [class.ring-2]="data()?.status === 'running'"
      [class.ring-violet-400]="data()?.status === 'running'"
      [class.border-emerald-500]="data()?.status === 'done'"
      [class.border-red-500]="data()?.status === 'error'"
    >
      <div class="text-[10px] font-semibold uppercase tracking-wide text-violet-600 dark:text-violet-400">
        Trigger
      </div>
      <div class="mt-1 truncate text-sm font-medium text-neutral-900 dark:text-neutral-100">
        {{ data()?.label || 'Start' }}
      </div>
      <handle type="source" position="right" />
    </div>
  `,
})
export class InputNodeComponent extends CustomNodeComponent<InputNodeData> {
  private selection = inject(WorkflowSelectionService);

  onSelect(): void {
    this.selection.select(this.node().id);
  }
}
