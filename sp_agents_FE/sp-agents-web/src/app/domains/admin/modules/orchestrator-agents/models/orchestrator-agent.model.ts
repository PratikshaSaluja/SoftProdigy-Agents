export type OrchestratorAgentConfig = {
  chatModelProvider: string;
  modelName: string;
};

export type OrchestratorAgent = {
  id: string;
  userId: string;
  name: string;
  description: string;
  slug: string;
  systemPrompt: string;
  subAgentIds: string[];
  enabled: boolean;
  config: OrchestratorAgentConfig;
  createdAt?: string;
  updatedAt?: string;
};

export type OrchestratorAgentPayload = {
  name: string;
  description?: string;
  slug: string;
  systemPrompt: string;
  subAgentIds: string[];
  enabled: boolean;
  chatModelProvider: string;
  modelName: string;
};
