import { Injectable, signal } from '@angular/core';

@Injectable()
export class WorkflowSelectionService {
  readonly selectedNodeId = signal<string | null>(null);

  select(nodeId: string): void {
    this.selectedNodeId.set(nodeId);
  }

  clear(): void {
    this.selectedNodeId.set(null);
  }
}
