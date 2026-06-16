export type SeoBriefRequestDto = {
  keyword_cluster: string[];
  geo: string;
  competitors: string[];
  client_id?: string;
};

export type SeoBriefResponseDto = {
  title: string;
  meta_description: string;
  target_keyword: string;
  cluster_keywords: string[];
  h1: string;
  h2_headings: string[];
  internal_link_suggestions: string[];
  word_count_target: number;
  brief_outline: string;
  confidence_score: number;
  asana_task_id: string;
};

export type SseStepEvent = { type: 'step'; label: string };
export type SseResultEvent = { type: 'result'; data: SeoBriefResponseDto };
export type SseErrorEvent = { type: 'error'; message: string };
export type SseDoneEvent = { type: 'done' };

export type SseEvent =
  | SseStepEvent
  | SseResultEvent
  | SseErrorEvent
  | SseDoneEvent;
