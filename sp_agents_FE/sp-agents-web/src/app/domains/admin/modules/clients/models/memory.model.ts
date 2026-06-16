/** Legacy API field; new writes use ``context`` only. */
export type MemoryType = 'insight' | 'decision' | 'problem' | 'milestone' | 'context';

export type MemorySource = 'discord' | 'chat' | 'agent_run' | 'manual';

export type MemorySourceKind = 'text' | 'google_sheet' | 'google_doc' | 'web_link';

export interface Memory {
  id: string;
  clientId: string;
  type: MemoryType;
  sourceKind?: MemorySourceKind;
  /** User-entered reference (note text, Sheet/Doc id or URL, web URL). */
  sourceRef?: string;
  /** Display line: same as user input / legacy content. */
  content: string;
  agentId: string;
  tags: string[];
  source: MemorySource;
  createdAt?: string;
  score?: number;
  chunkCount?: number;
}

export interface MemoryWritePayload {
  client_id: string;
  source_kind: MemorySourceKind;
  source_ref: string;
  google_access_token?: string;
  agent_id?: string;
  tags?: string[];
  source?: MemorySource;
}

/** Grounded answer from ``POST /memories/rag`` (retrieval + LLM). */
export interface MemoryRagSource {
  id: string;
  clientId: string;
  type: MemoryType;
  sourceKind?: MemorySourceKind;
  sourceRef?: string;
  score?: number;
  contentSnippet: string;
}

export interface MemoryRagResponse {
  answer: string;
  sources: MemoryRagSource[];
  retrievalCount: number;
}
