/** LLM routing from Firestore `agents/{id}.config` */
export type AgentConfig = {
  chatModelProvider: string;
  modelName: string;
};

/** Agent row from `GET /chat/agents` (Firestore `agents` collection). */
export type Agent = {
  id: string;
  type?: 'sub_agent' | 'orchestrator' | 'system';
  name: string;
  description: string;
  /** Firestore `enabled` */
  enabled?: boolean;
  /** Derived for menus: `!enabled` */
  disabled?: boolean;
  slug?: string;
  icon?: string;
  sortOrder?: number;
  config?: AgentConfig;
};
