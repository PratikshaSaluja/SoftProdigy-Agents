import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  OnDestroy,
  OnInit,
  signal,
  viewChild,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog, MatDialogModule, MAT_DIALOG_DATA } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { ActivatedRoute, RouterLink } from '@angular/router';
import {
  createEdge,
  createNode,
  isComponentNode,
  MiniMapComponent,
  type Connection,
  type Edge,
  type Node,
  Vflow,
  VflowComponent,
} from 'ngx-vflow';
import { Subscription } from 'rxjs';
import type { Agent } from '@/app/domains/admin/modules/chats/models/agent.model';
import { ChatService } from '@/app/domains/admin/modules/chats/services/chat.service';
import { CanvaIntegrationService } from '@/app/domains/admin/modules/chats/services/canva-integration.service';
import { InputNodeComponent } from '../components/nodes/input-node.component';
import { SubAgentNodeComponent } from '../components/nodes/sub-agent-node.component';
import type {
  Workflow,
  WorkflowDefinition,
  WorkflowDefinitionEdge,
  WorkflowDefinitionNode,
  WorkflowNodeStatus,
  WorkflowSseEvent,
} from '../models/workflow.model';
import { WorkflowService } from '../services/workflow.service';
import { WorkflowSelectionService } from '../services/workflow-selection.service';

function newId(prefix: string): string {
  return `${prefix}-${crypto.randomUUID().slice(0, 8)}`;
}

@Component({
  selector: 'workflow-run-dialog',
  imports: [FormsModule, MatDialogModule, MatFormFieldModule, MatInputModule, MatButtonModule],
  template: `
    <h2 mat-dialog-title>{{ data.title }}</h2>
    <div mat-dialog-content class="flex flex-col gap-3 pt-2">
      <mat-form-field appearance="outline" class="w-full">
        <mat-label>{{ data.label }}</mat-label>
        <textarea matInput rows="4" [(ngModel)]="inputText" [placeholder]="data.placeholder"></textarea>
      </mat-form-field>
    </div>
    <div mat-dialog-actions align="end">
      <button mat-button type="button" [mat-dialog-close]="null">Cancel</button>
      <button mat-flat-button color="primary" type="button" [disabled]="!inputText.trim()" [mat-dialog-close]="inputText.trim()">
        Run
      </button>
    </div>
  `,
})
class WorkflowRunDialog {
  inputText: string;
  data: { title: string; label: string; placeholder: string };

  constructor() {
    const config = inject<{ title?: string; label?: string; placeholder?: string; initialInput?: string }>(
      MAT_DIALOG_DATA,
      { optional: true },
    );
    this.data = {
      title: config?.title ?? 'Run workflow',
      label: config?.label ?? 'Initial input',
      placeholder: config?.placeholder ?? 'Enter the starting prompt...',
    };
    this.inputText = config?.initialInput ?? '';
  }
}

@Component({
  selector: 'workflow-editor',
  changeDetection: ChangeDetectionStrategy.OnPush,
  providers: [WorkflowSelectionService],
  imports: [
    RouterLink,
    FormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
    MatDialogModule,
    ...Vflow,
    MiniMapComponent,
  ],
  template: `
    <div class="flex h-[calc(100vh-4rem)] min-h-[560px] flex-col bg-neutral-100 dark:bg-neutral-950">
      <div class="flex shrink-0 items-center gap-3 border-b border-neutral-200 bg-white px-4 py-3 dark:border-neutral-800 dark:bg-neutral-900">
        <a class="inline-flex items-center gap-1 text-sm text-neutral-600 hover:text-neutral-900 dark:text-neutral-400" routerLink="/admin/workflows">
          <mat-icon class="icon-size-4" svgIcon="arrow-left" />
        </a>
        <div class="min-w-0 flex-auto">
          <h1 class="truncate text-lg font-semibold text-neutral-900 dark:text-neutral-100">
            {{ workflow()?.name || 'Workflow' }}
          </h1>
          <p class="truncate text-xs text-neutral-500">{{ workflow()?.description }}</p>
        </div>
        @if (saveError()) {
          <span class="text-sm text-red-600">{{ saveError() }}</span>
        }
        @if (runError()) {
          <span class="text-sm text-red-600">{{ runError() }}</span>
        }
        @if (canvaError()) {
          <span class="text-sm text-red-600">{{ canvaError() }}</span>
        }
        @if (showCanvaConnect()) {
          <button
            mat-stroked-button
            type="button"
            class="!text-xs"
            [disabled]="canvaConnecting() || running()"
            (click)="onCanvaConnectClick()"
          >
            @if (canvaConnecting()) {
              Connecting…
            } @else if (canvaConnected()) {
              Canva connected
            } @else {
              Connect Canva
            }
          </button>
        }
        @if (running() && runningNodeLabel()) {
          <span class="inline-flex items-center gap-1 rounded-full bg-sky-100 px-3 py-1 text-xs font-medium text-sky-700 dark:bg-sky-950 dark:text-sky-200">
            <mat-progress-spinner mode="indeterminate" diameter="14" />
            Running {{ runningNodeLabel() }}
          </span>
        }
        @if (running()) {
          <button mat-stroked-button color="warn" type="button" (click)="stopExecution()">
            <mat-icon class="icon-size-4" svgIcon="square-stop" />
            {{ runningScope() === 'node' ? 'Stop node' : 'Stop workflow' }}
          </button>
        }
        <button mat-stroked-button type="button" (click)="save()" [disabled]="saving() || !workflow()">
          @if (saving()) {
            <mat-progress-spinner mode="indeterminate" diameter="18" />
          } @else {
            Save
          }
        </button>
        <button mat-flat-button color="primary" type="button" (click)="run()" [disabled]="running() || !workflow()">
          @if (running()) {
            <mat-progress-spinner mode="indeterminate" diameter="18" />
          } @else {
            <ng-container>
              <mat-icon class="icon-size-4" svgIcon="play" />
              Run
            </ng-container>
          }
        </button>
      </div>

      @if (loading()) {
        <div class="flex flex-auto items-center justify-center">
          <mat-progress-spinner mode="indeterminate" diameter="40" />
        </div>
      } @else if (loadError()) {
        <div class="flex flex-auto items-center justify-center text-red-600">{{ loadError() }}</div>
      } @else {
        <div class="flex min-h-0 flex-auto">
          <!-- Palette -->
          <aside class="w-56 shrink-0 overflow-y-auto border-r border-neutral-200 bg-white p-3 dark:border-neutral-800 dark:bg-neutral-900">
            <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-neutral-500">Sub-agents</p>
            <div class="flex flex-col gap-2">
              @for (agent of subAgents(); track agent.id) {
                <button
                  type="button"
                  class="flex items-center gap-2 rounded-lg border border-neutral-200 px-3 py-2 text-left text-sm hover:border-sky-400 hover:bg-sky-50 dark:border-neutral-700 dark:hover:bg-sky-950/30"
                  (click)="addSubAgentNode(agent)"
                >
                  <mat-icon class="icon-size-4 text-sky-600" svgIcon="bot" />
                  <span class="truncate">{{ agent.name }}</span>
                </button>
              }
            </div>
          </aside>

          <!-- Canvas -->
          <div class="relative min-w-0 flex-auto">
            <vflow
              #vflow
              view="auto"
              [nodes]="vflowNodes()"
              [edges]="vflowEdges()"
              [background]="{ type: 'dots', color: '#d4d4d8' }"
              [alignmentHelper]="true"
              [snapGrid]="[20, 20]"
              (connect)="onConnect($event)"
              (nodesChanges.select)="onNodeSelectChange($event)"
            >
              <mini-map position="bottom-right" />
            </vflow>
          </div>

          @if (selectedNode()) {
            <!-- Properties -->
            <aside class="w-72 min-w-72 max-w-72 shrink-0 overflow-y-auto border-l border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-900">
              <div class="mb-3 flex items-center justify-between">
                <p class="text-xs font-semibold uppercase tracking-wide text-neutral-500">Properties</p>
                <button mat-button type="button" class="text-xs" (click)="closeDetailsPanel()">
                  Close panel
                </button>
              </div>
              @if (selectedNode()!.type === 'input') {
              <mat-form-field appearance="outline" class="w-full">
                <mat-label>Label</mat-label>
                <input matInput [ngModel]="selectedNode()!.label" (ngModelChange)="updateSelectedNode({ label: $event })" />
              </mat-form-field>
              <div class="rounded-lg border border-violet-200 bg-violet-50 p-3 dark:border-violet-900 dark:bg-violet-950/30">
                <p class="text-xs font-medium text-violet-700 dark:text-violet-300">Sends output to</p>
                @if (selectedDownstreamLabels().length === 0) {
                  <p class="mt-1 text-sm text-amber-700 dark:text-amber-300">
                    Not connected — drag from this node's right handle to a sub-agent.
                  </p>
                } @else {
                  <ul class="mt-1 list-inside list-disc text-sm font-medium text-neutral-800 dark:text-neutral-100">
                    @for (name of selectedDownstreamLabels(); track name) {
                      <li>{{ name }}</li>
                    }
                  </ul>
                }
                <p class="mt-2 text-xs text-neutral-600 dark:text-neutral-400">
                  Text entered when you click Run is passed to connected sub-agents.
                </p>
              </div>
              } @else {
              <div class="flex flex-col gap-3">
                <div>
                  <p class="text-xs text-neutral-500">Sub-agent</p>
                  <p class="text-sm font-medium break-words">{{ selectedNode()!.label || selectedNode()!.subAgentId }}</p>
                </div>
                @if (selectedNode()!.subAgentId === 'canva') {
                  <div class="rounded-lg border border-amber-200 bg-amber-50 p-3 dark:border-amber-900 dark:bg-amber-950/30">
                    <p class="text-xs font-medium text-amber-800 dark:text-amber-200">Canva account</p>
                    <p class="mt-1 text-xs text-neutral-600 dark:text-neutral-400">
                      Connect your Canva account before running this node so designs can be created on your behalf.
                    </p>
                    <button
                      mat-stroked-button
                      type="button"
                      class="mt-2 !text-xs"
                      [disabled]="canvaConnecting() || running()"
                      (click)="onCanvaConnectClick()"
                    >
                      @if (canvaConnecting()) {
                        Connecting…
                      } @else if (canvaConnected()) {
                        Canva connected
                      } @else {
                        Connect Canva
                      }
                    </button>
                  </div>
                }
                <div class="rounded-lg border border-sky-200 bg-sky-50 p-3 dark:border-sky-900 dark:bg-sky-950/30">
                  <p class="text-xs font-medium text-sky-700 dark:text-sky-300">Receives input from</p>
                  @if (selectedUpstreamLabels().length === 0) {
                    <p class="mt-1 text-sm text-amber-700 dark:text-amber-300">
                      Not connected — connect an arrow into this node's left handle.
                    </p>
                  } @else {
                    <ul class="mt-1 list-inside list-disc text-sm font-medium text-neutral-800 dark:text-neutral-100">
                      @for (name of selectedUpstreamLabels(); track name) {
                        <li>{{ name }}</li>
                      }
                    </ul>
                  }
                  <p class="mt-2 text-xs text-neutral-600 dark:text-neutral-400">
                    Upstream output is appended below your role text when this node runs.
                  </p>
                </div>
                <mat-form-field appearance="outline" class="w-full">
                  <mat-label>Role / instructions</mat-label>
                  <textarea
                    matInput
                    rows="6"
                    [ngModel]="selectedNode()!.role"
                    (ngModelChange)="updateSelectedNode({ role: $event })"
                    placeholder="Describe what this sub-agent should do with the incoming text from the connected upstream node(s). Example: Summarize the input and extract 3 action items."
                  ></textarea>
                  <mat-hint>The upstream node's output is passed in automatically at run time.</mat-hint>
                </mat-form-field>
                @if (selectedNodeExecution()) {
                  <div class="rounded-lg border border-neutral-200 p-3 dark:border-neutral-700">
                    <p class="text-xs font-semibold uppercase tracking-wide text-neutral-500">Last execution</p>
                    <p class="mt-2 text-xs font-medium text-neutral-600 dark:text-neutral-300">Input</p>
                    <pre class="mt-1 max-h-32 overflow-auto whitespace-pre-wrap rounded bg-neutral-100 p-2 text-xs text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">{{ selectedNodeExecution()!.input }}</pre>
                    <p class="mt-3 text-xs font-medium text-neutral-600 dark:text-neutral-300">Output</p>
                    <pre class="mt-1 max-h-32 overflow-auto whitespace-pre-wrap rounded bg-neutral-100 p-2 text-xs text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">{{ selectedNodeExecution()!.output }}</pre>
                  </div>
                }
                <button
                  mat-stroked-button
                  color="primary"
                  type="button"
                  (click)="runSelectedNode()"
                  [disabled]="running() || !selectedNode()!.role?.trim()"
                >
                  @if (running() && runningNodeId() === selectedNodeId()) {
                    <mat-progress-spinner mode="indeterminate" diameter="18" />
                  } @else {
                    <ng-container>
                      <mat-icon class="icon-size-4" svgIcon="play" />
                      Run this node
                    </ng-container>
                  }
                </button>
                @if (running() && runningNodeId() === selectedNodeId()) {
                  <button mat-stroked-button color="warn" type="button" (click)="stopExecution()">
                    <mat-icon class="icon-size-4" svgIcon="square-stop" />
                    Stop this node
                  </button>
                }
                <button mat-stroked-button color="warn" type="button" (click)="deleteSelectedNode()">
                  Delete node
                </button>
              </div>
              }

              @if (runOutput()) {
                <div class="mt-6 border-t border-neutral-200 pt-4 dark:border-neutral-700">
                  <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-neutral-500">Final output</p>
                  <pre class="max-h-48 overflow-auto whitespace-pre-wrap rounded-lg bg-neutral-100 p-3 text-xs dark:bg-neutral-800">{{ runOutput() }}</pre>
                </div>
              }
              @if (stepOutputs().length > 0) {
                <div class="mt-4">
                  <p class="mb-1 text-xs font-semibold uppercase tracking-wide text-neutral-500">Step outputs</p>
                  <p class="mb-2 text-xs text-neutral-500">
                    Expand each step to verify the output passed to the next node.
                  </p>
                  @for (step of stepOutputs(); track step.nodeId) {
                    <details
                      class="mb-2 rounded-lg border border-neutral-200 p-2 dark:border-neutral-700"
                      [open]="step.nodeId === selectedNodeId()"
                    >
                      <summary class="cursor-pointer text-xs font-medium">
                        Step {{ step.stepIndex }}: {{ step.label }}
                      </summary>
                      <p class="mt-2 text-xs text-neutral-500">
                        Input from:
                        <span class="font-medium text-neutral-700 dark:text-neutral-300">{{ step.inputFromLabel }}</span>
                      </p>
                      <pre class="mt-2 max-h-32 overflow-auto whitespace-pre-wrap rounded bg-neutral-100 p-2 text-xs text-neutral-600 dark:bg-neutral-800 dark:text-neutral-400">{{ step.output }}</pre>
                    </details>
                  }
                </div>
              }
            </aside>
          }
        </div>
      }
    </div>
  `,
})
export default class WorkflowEditor implements OnInit, OnDestroy {
  private route = inject(ActivatedRoute);
  private workflowService = inject(WorkflowService);
  private chatService = inject(ChatService);
  private canvaIntegration = inject(CanvaIntegrationService);
  private dialog = inject(MatDialog);
  private selection = inject(WorkflowSelectionService);

  vflow = viewChild<VflowComponent>('vflow');

  workflow = signal<Workflow | null>(null);
  loading = signal(true);
  loadError = signal<string | null>(null);
  saving = signal(false);
  saveError = signal<string | null>(null);
  running = signal(false);
  runningNodeId = signal<string | null>(null);
  runningScope = signal<'workflow' | 'node' | null>(null);
  runError = signal<string | null>(null);
  runOutput = signal<string | null>(null);
  stepOutputs = signal<
    {
      nodeId: string;
      label: string;
      input: string;
      output: string;
      stepIndex: number;
      inputFromLabel: string;
    }[]
  >([]);
  runInput = signal('');
  nodeOutputsById = signal<Record<string, string>>({});

  canvaConnected = signal(false);
  canvaConnecting = signal(false);
  canvaError = signal<string | null>(null);

  subAgents = signal<Agent[]>([]);
  graphNodes = signal<WorkflowDefinitionNode[]>([]);
  graphEdges = signal<WorkflowDefinitionEdge[]>([]);
  nodeStatuses = signal<Record<string, WorkflowNodeStatus>>({});

  selectedNode = computed(() => {
    const id = this.selection.selectedNodeId();
    if (!id) return null;
    return this.graphNodes().find((n) => n.id === id) ?? null;
  });

  selectedNodeId = computed(() => this.selection.selectedNodeId());

  runningNodeLabel = computed(() => {
    const id = this.runningNodeId();
    if (!id) return null;
    return this.nodeLabel(this.graphNodes().find((n) => n.id === id));
  });

  selectedNodeExecution = computed(() => {
    const nodeId = this.selectedNodeId();
    if (!nodeId) return null;
    return this.stepOutputs().find((step) => step.nodeId === nodeId) ?? null;
  });

  selectedUpstreamLabels = computed(() => {
    const node = this.selectedNode();
    if (!node || node.type === 'input') return [];
    return this.graphEdges()
      .filter((edge) => edge.target === node.id)
      .map((edge) => this.nodeLabel(this.graphNodes().find((n) => n.id === edge.source)));
  });

  selectedDownstreamLabels = computed(() => {
    const node = this.selectedNode();
    if (!node) return [];
    return this.graphEdges()
      .filter((edge) => edge.source === node.id)
      .map((edge) => this.nodeLabel(this.graphNodes().find((n) => n.id === edge.target)));
  });

  hasCanvaNode = computed(() =>
    this.graphNodes().some((n) => n.type === 'sub_agent' && n.subAgentId === 'canva'),
  );

  showCanvaConnect = computed(
    () =>
      this.hasCanvaNode() ||
      (this.selectedNode()?.type === 'sub_agent' && this.selectedNode()?.subAgentId === 'canva'),
  );

  vflowNodes = signal<Node[]>([]);
  vflowEdges = signal<Edge[]>([]);

  private subs = new Subscription();
  private executeSubscription: Subscription | null = null;
  private positionSyncTimer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    effect(() => {
      const v = this.vflow();
      if (!v) return;
      this.subs.unsubscribe();
      this.subs = new Subscription();
      this.subs.add(
        v.nodesChange$.subscribe((changes: import('ngx-vflow').NodeChange[]) => {
          for (const change of changes) {
            if (change.type === 'position') {
              this.schedulePositionSync();
            }
          }
        }),
      );
    });
  }

  ngOnInit(): void {
    const slug = this.route.snapshot.paramMap.get('slug') ?? '';
    this.refreshCanvaStatus();
    this.chatService.getAgents().subscribe({
      next: (agents) => {
        this.subAgents.set(agents.filter((a) => a.type !== 'orchestrator' && a.enabled !== false));
      },
    });
    this.workflowService.getBySlug(slug).subscribe({
      next: (wf) => {
        this.workflow.set(wf);
        this.graphNodes.set([...wf.definition.nodes]);
        this.graphEdges.set([...wf.definition.edges]);
        this.syncCanvasFromGraph();
        this.loading.set(false);
      },
      error: (err: Error) => {
        this.loadError.set(err.message ?? 'Failed to load workflow');
        this.loading.set(false);
      },
    });
  }

  refreshCanvaStatus(): void {
    this.canvaIntegration.getStatus().subscribe({
      next: (status) => {
        this.canvaConnected.set(status.connected);
      },
      error: () => this.canvaConnected.set(false),
    });
  }

  onCanvaConnectClick(): void {
    if (this.canvaConnected()) {
      this.disconnectCanva();
      return;
    }
    this.connectCanva();
  }

  connectCanva(): void {
    if (this.canvaConnecting()) return;
    this.canvaConnecting.set(true);
    this.canvaError.set(null);
    this.canvaIntegration.connectWithPopup().subscribe({
      next: () => {
        this.canvaConnecting.set(false);
        this.canvaConnected.set(true);
      },
      error: (err: Error) => {
        this.canvaConnecting.set(false);
        this.canvaError.set(err.message ?? 'Failed to connect Canva.');
      },
    });
  }

  disconnectCanva(): void {
    this.canvaIntegration.disconnect().subscribe({
      next: () => this.canvaConnected.set(false),
      error: () => this.canvaError.set('Failed to disconnect Canva.'),
    });
  }

  ngOnDestroy(): void {
    this.stopExecution();
    this.subs.unsubscribe();
    if (this.positionSyncTimer) clearTimeout(this.positionSyncTimer);
  }

  stopExecution(): void {
    if (!this.running()) return;
    this.executeSubscription?.unsubscribe();
    this.executeSubscription = null;
    this.onExecutionStopped();
  }

  private onExecutionStopped(cancelledNodeId?: string): void {
    const nodeId = cancelledNodeId || this.runningNodeId();
    if (nodeId) {
      this.setNodeStatus(nodeId, 'cancelled');
    }
    this.running.set(false);
    this.runningNodeId.set(null);
    this.runningScope.set(null);
  }

  addSubAgentNode(agent: Agent): void {
    const id = newId('node');
    const node: WorkflowDefinitionNode = {
      id,
      type: 'sub_agent',
      label: agent.name,
      subAgentId: agent.id,
      role: '',
      position: { x: 280 + this.graphNodes().length * 40, y: 180 + this.graphNodes().length * 20 },
    };
    this.graphNodes.update((nodes) => [...nodes, node]);
    this.vflowNodes.update((nodes) => [
      ...nodes,
      this.buildVflowNode(node, 'idle'),
    ]);
    this.selection.select(id);
    this.selection.pinSubAgent(id);
  }

  onNodeSelectChange(changes: import('ngx-vflow').NodeSelectedChange[]): void {
    for (const change of changes) {
      if (change.selected) {
        this.selection.select(change.id);
        const node = this.graphNodes().find((n) => n.id === change.id);
        if (node?.type === 'sub_agent') {
          this.selection.pinSubAgent(change.id);
        }
      } else if (this.selection.selectedNodeId() === change.id) {
        this.selection.clear();
      }
    }
  }

  onConnect(connection: Connection): void {
    const exists = this.graphEdges().some(
      (e) => e.source === connection.source && e.target === connection.target,
    );
    if (exists) return;
    const id = newId('e');
    const edgeDef: WorkflowDefinitionEdge = {
      id,
      source: connection.source,
      target: connection.target,
    };
    const edge = createEdge({
      id,
      source: connection.source,
      target: connection.target,
      curve: 'smooth-step',
    }) as Edge;
    this.graphEdges.update((edges) => [...edges, edgeDef]);
    this.vflowEdges.update((edges) => [...edges, edge]);
  }

  updateSelectedNode(patch: Partial<WorkflowDefinitionNode>): void {
    const id = this.selectedNodeId();
    if (!id) return;
    this.graphNodes.update((nodes) =>
      nodes.map((n) => (n.id === id ? { ...n, ...patch } : n)),
    );
    const vf = this.vflow()?.getNode(id);
    if (vf && isComponentNode(vf) && vf.data) {
      const current = vf.data();
      if (current && typeof current === 'object') {
        vf.data.set({ ...current, ...patch });
      }
    }
  }

  deleteSelectedNode(): void {
    const id = this.selectedNodeId();
    if (!id) return;
    const node = this.graphNodes().find((n) => n.id === id);
    if (!node || node.type === 'input') return;
    this.graphNodes.update((nodes) => nodes.filter((n) => n.id !== id));
    this.graphEdges.update((edges) => edges.filter((e) => e.source !== id && e.target !== id));
    this.vflowNodes.update((nodes) => nodes.filter((n) => n.id !== id));
    this.vflowEdges.update((edges) => edges.filter((e) => e.source !== id && e.target !== id));
    this.selection.clear();
    if (this.selection.selectedSubAgentNodeId() === id) {
      this.selection.clearPinnedSubAgent();
    }
  }

  clearSelectedNode(): void {
    this.selection.clear();
  }

  closeDetailsPanel(): void {
    this.selection.closeDetailsPanel();
  }

  save(): void {
    const wf = this.workflow();
    if (!wf) return;
    this.syncPositionsFromCanvas();
    const definition = this.currentDefinition();
    this.saving.set(true);
    this.saveError.set(null);
    this.workflowService.update(wf.id, { definition }).subscribe({
      next: (updated) => {
        this.workflow.set(updated);
        this.saving.set(false);
      },
      error: (err: Error) => {
        this.saveError.set(err.message ?? 'Failed to save workflow');
        this.saving.set(false);
      },
    });
  }

  run(): void {
    const wf = this.workflow();
    if (!wf) return;
    this.syncPositionsFromCanvas();
    const dialogRef = this.dialog.open(WorkflowRunDialog, { width: '480px' });
    dialogRef.afterClosed().subscribe((input: string | null) => {
      if (!input) return;
      this.executeWorkflow(wf.id, input);
    });
  }

  runSelectedNode(): void {
    const node = this.selectedNode();
    const wf = this.workflow();
    if (!node || node.type !== 'sub_agent' || !wf) return;

    const upstreamIds = this.graphEdges()
      .filter((edge) => edge.target === node.id)
      .map((edge) => edge.source);
    const defaultInput = this.resolveNodeInput(upstreamIds);

    this.syncPositionsFromCanvas();
    const dialogRef = this.dialog.open(WorkflowRunDialog, {
      width: '480px',
      data: {
        title: `Run ${node.label || 'node'}`,
        label: 'Input for this node',
        placeholder: 'Enter the text this sub-agent should process...',
        initialInput: defaultInput,
      },
    });
    dialogRef.afterClosed().subscribe((input: string | null) => {
      if (!input) return;
      this.executeWorkflow(wf.id, input, node.id);
    });
  }

  private executeWorkflow(workflowId: string, input: string, targetNodeId?: string): void {
    this.stopExecution();
    this.syncPositionsFromCanvas();
    const definition = this.currentDefinition();
    this.running.set(true);
    this.runningNodeId.set(null);
    this.runningScope.set(targetNodeId ? 'node' : 'workflow');
    this.runError.set(null);
    this.runInput.set(input);

    if (targetNodeId) {
      this.setNodeStatus(targetNodeId, 'idle');
    } else {
      this.runOutput.set(null);
      this.stepOutputs.set([]);
      this.nodeOutputsById.set({});
      this.resetNodeStatuses();
    }

    this.workflowService.update(workflowId, { definition }).subscribe({
      next: () => {
        this.executeSubscription = this.workflowService.execute(workflowId, input, targetNodeId).subscribe({
          next: (event) => this.handleRunEvent(event, targetNodeId),
          error: (err: Error) => {
            if (err.name === 'AbortError') return;
            this.runError.set(err.message ?? 'Workflow execution failed');
            this.running.set(false);
            this.runningNodeId.set(null);
            this.runningScope.set(null);
            this.executeSubscription = null;
          },
          complete: () => {
            if (this.running()) {
              this.running.set(false);
              this.runningNodeId.set(null);
              this.runningScope.set(null);
            }
            this.executeSubscription = null;
          },
        });
      },
      error: (err: Error) => {
        this.runError.set(err.message ?? 'Failed to save workflow before run');
        this.running.set(false);
        this.runningNodeId.set(null);
        this.runningScope.set(null);
      },
    });
  }

  private handleRunEvent(event: WorkflowSseEvent, targetNodeId?: string): void {
    if (event.type === 'node_start') {
      this.runningNodeId.set(event.node_id);
      this.setNodeStatus(event.node_id, 'running');
    } else if (event.type === 'node_complete') {
      this.runningNodeId.set(null);
      this.setNodeStatus(event.node_id, 'done');
      const node = this.graphNodes().find((n) => n.id === event.node_id);
      const upstreamIds = this.graphEdges()
        .filter((edge) => edge.target === event.node_id)
        .map((edge) => edge.source);
      const inputFromLabel =
        upstreamIds.length === 0
          ? 'Run dialog (no upstream connection)'
          : upstreamIds
              .map((id) => this.nodeLabel(this.graphNodes().find((n) => n.id === id)))
              .join(', ');
      const step = {
        nodeId: event.node_id,
        label: node?.label || event.sub_agent_id,
        input: targetNodeId ? this.runInput() : this.resolveNodeInput(upstreamIds),
        output: event.output,
        stepIndex: 0,
        inputFromLabel,
      };
      this.stepOutputs.update((steps) => {
        const filtered = steps.filter((s) => s.nodeId !== event.node_id);
        return [
          ...filtered,
          { ...step, stepIndex: targetNodeId ? filtered.length + 1 : steps.length + 1 },
        ];
      });
      this.nodeOutputsById.update((outputs) => ({ ...outputs, [event.node_id]: event.output }));
    } else if (event.type === 'node_error') {
      this.runningNodeId.set(null);
      this.setNodeStatus(event.node_id, 'error');
    } else if (event.type === 'cancelled') {
      this.onExecutionStopped(event.node_id || undefined);
    } else if (event.type === 'error') {
      this.runError.set(event.message);
    } else if (event.type === 'done') {
      if (!targetNodeId) {
        this.runOutput.set(event.output);
      }
    }
  }

  private nodeLabel(node: WorkflowDefinitionNode | undefined): string {
    if (!node) return 'Unknown';
    if (node.type === 'input') return node.label || 'Start';
    return node.label || node.subAgentId || 'Sub-agent';
  }

  private currentDefinition(): WorkflowDefinition {
    const wf = this.workflow();
    return {
      viewport: wf?.definition.viewport ?? { x: 0, y: 0, zoom: 1 },
      nodes: this.graphNodes(),
      edges: this.graphEdges(),
    };
  }

  private syncCanvasFromGraph(): void {
    const statuses = this.nodeStatuses();
    this.vflowNodes.set(this.graphNodes().map((n) => this.buildVflowNode(n, statuses[n.id] ?? 'idle')));
    this.vflowEdges.set(
      this.graphEdges().map(
        (edge) =>
          createEdge({
            id: edge.id,
            source: edge.source,
            target: edge.target,
            curve: 'smooth-step',
          }) as Edge,
      ),
    );
  }

  private buildVflowNode(
    n: WorkflowDefinitionNode,
    status: WorkflowNodeStatus,
  ): Node {
    if (n.type === 'input') {
      return createNode({
        id: n.id,
        type: InputNodeComponent,
        point: { x: n.position.x, y: n.position.y },
        data: { label: n.label || 'Start', status },
      }) as Node;
    }
    return createNode({
      id: n.id,
      type: SubAgentNodeComponent,
      point: { x: n.position.x, y: n.position.y },
      data: {
        label: n.label || n.subAgentId || 'Sub-agent',
        subAgentId: n.subAgentId || '',
        role: n.role || '',
        status,
      },
    }) as Node;
  }

  private schedulePositionSync(): void {
    if (this.positionSyncTimer) clearTimeout(this.positionSyncTimer);
    this.positionSyncTimer = setTimeout(() => this.syncPositionsFromCanvas(), 100);
  }

  private syncPositionsFromCanvas(): void {
    const v = this.vflow();
    if (!v) return;
    this.graphNodes.update((nodes) =>
      nodes.map((n) => {
        const vfNode = v.getNode(n.id);
        if (!vfNode) return n;
        const point = vfNode.point();
        return { ...n, position: { x: point.x, y: point.y } };
      }),
    );
  }

  private resetNodeStatuses(): void {
    const statuses: Record<string, WorkflowNodeStatus> = {};
    for (const n of this.graphNodes()) statuses[n.id] = 'idle';
    this.nodeStatuses.set(statuses);
    for (const n of this.graphNodes()) {
      this.setNodeStatus(n.id, 'idle');
    }
  }

  private resolveNodeInput(upstreamIds: string[]): string {
    const outputs = this.nodeOutputsById();
    if (upstreamIds.length === 0) return this.runInput();
    const input = upstreamIds.map((id) => outputs[id]).filter(Boolean).join('\n\n---\n\n');
    return input || this.runInput();
  }

  private setNodeStatus(nodeId: string, status: WorkflowNodeStatus): void {
    this.nodeStatuses.update((s) => ({ ...s, [nodeId]: status }));
    const vf = this.vflow()?.getNode(nodeId);
    if (vf && isComponentNode(vf) && vf.data) {
      const current = vf.data();
      if (current && typeof current === 'object') {
        vf.data.set({ ...current, status });
      }
    }
  }
}
