import { Injectable, signal } from '@angular/core';

@Injectable()
export class WorkflowSelectionService {
  readonly selectedNodeId = signal<string | null>(null);
  readonly selectedSubAgentNodeId = signal<string | null>(null);

  select(nodeId: string): void {
    this.selectedNodeId.set(nodeId);
  }

  pinSubAgent(nodeId: string): void {
    this.selectedSubAgentNodeId.set(nodeId);
  }

  clear(): void {
    this.selectedNodeId.set(null);
  }

  clearPinnedSubAgent(): void {
    this.selectedSubAgentNodeId.set(null);
  }

  closeDetailsPanel(): void {
    this.selectedNodeId.set(null);
    this.selectedSubAgentNodeId.set(null);
  }
}
