export type WorkflowNodeType = 'input' | 'sub_agent';

export type WorkflowNodeStatus = 'idle' | 'running' | 'done' | 'error' | 'cancelled';

export type WorkflowDefinitionNode = {
  id: string;
  type: WorkflowNodeType;
  label?: string;
  subAgentId?: string;
  role?: string;
  position: { x: number; y: number };
};

export type WorkflowDefinitionEdge = {
  id: string;
  source: string;
  target: string;
};

export type WorkflowDefinition = {
  viewport: { x: number; y: number; zoom: number };
  nodes: WorkflowDefinitionNode[];
  edges: WorkflowDefinitionEdge[];
};

export type Workflow = {
  id: string;
  userId: string;
  name: string;
  description: string;
  slug: string;
  enabled: boolean;
  definition: WorkflowDefinition;
  createdAt?: string;
  updatedAt?: string;
};

export type WorkflowPayload = {
  name: string;
  description?: string;
  slug: string;
  enabled: boolean;
  definition?: WorkflowDefinition;
};

export type WorkflowSseEvent =
  | { type: 'node_start'; node_id: string; sub_agent_id: string }
  | { type: 'node_complete'; node_id: string; sub_agent_id: string; output: string }
  | { type: 'node_error'; node_id: string; sub_agent_id: string; message: string }
  | { type: 'error'; message: string }
  | {
      type: 'cancelled';
      node_id: string;
      sub_agent_id?: string;
      scope: 'workflow' | 'node';
      message: string;
    }
  | { type: 'done'; output: string; steps: { node_id: string; sub_agent_id: string; output: string }[] };
