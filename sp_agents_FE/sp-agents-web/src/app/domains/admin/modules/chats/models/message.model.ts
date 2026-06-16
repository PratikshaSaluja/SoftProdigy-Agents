export type MessageRole = 'user' | 'assistant';

/** A persisted message loaded from the API. */
export type Message = {
  id: string;
  conversationId: string;
  role: MessageRole;
  /** Plain text / markdown string, or a structured JSON object from an agent. */
  content: string | Record<string, unknown>;
  agentId: string | null;
  createdAt: string;
};

/** An in-progress assistant message shown while the stream is active. */
export type PendingMessage = {
  role: 'assistant';
  agentId: string;
  /** Step labels emitted by the agent while it runs tools. */
  steps: string[];
  /** Set when the agent emits a result or the stream completes. */
  content: string | Record<string, unknown> | null;
  isStreaming: boolean;
  error: string | null;
};

export type ChatSseStep = { type: 'step'; label: string };
export type ChatSseResult = { type: 'result'; data: unknown };
export type ChatSseError = { type: 'error'; message: string };
export type ChatSseDone = { type: 'done' };
export type ChatSseMeta = { type: 'meta'; agent_id: string };
export type ChatSseEvent =
  | ChatSseStep
  | ChatSseResult
  | ChatSseError
  | ChatSseDone
  | ChatSseMeta;
