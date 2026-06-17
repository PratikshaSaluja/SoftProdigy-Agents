import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { map, Observable } from 'rxjs';
import { environment } from '@/environments/environment';
import type {
  OrchestratorAgent,
  OrchestratorAgentPayload,
} from '../models/orchestrator-agent.model';

function mapOrchestratorAgent(raw: Record<string, unknown>): OrchestratorAgent {
  const cfg = (raw['config'] ?? {}) as Record<string, unknown>;
  return {
    id: String(raw['id'] ?? ''),
    userId: String(raw['user_id'] ?? ''),
    name: String(raw['name'] ?? ''),
    description: String(raw['description'] ?? ''),
    slug: String(raw['slug'] ?? ''),
    systemPrompt: String(raw['system_prompt'] ?? ''),
    subAgentIds: Array.isArray(raw['sub_agent_ids'])
      ? raw['sub_agent_ids'].map((id) => String(id))
      : [],
    enabled: raw['enabled'] !== false,
    config: {
      chatModelProvider: String(cfg['chat_model_provider'] ?? 'openai'),
      modelName: String(cfg['model_name'] ?? 'gpt-4o-mini'),
    },
    createdAt:
      raw['created_at'] != null ? String(raw['created_at']) : undefined,
    updatedAt:
      raw['updated_at'] != null ? String(raw['updated_at']) : undefined,
  };
}

@Injectable({ providedIn: 'root' })
export class OrchestratorAgentService {
  private http = inject(HttpClient);
  private base = environment.apiBaseUrl.replace(/\/$/, '');

  list(): Observable<OrchestratorAgent[]> {
    return this.http.get<unknown[]>(`${this.base}/orchestrator-agents`).pipe(
      map((rows) => rows.map((row) => mapOrchestratorAgent(row as Record<string, unknown>))),
    );
  }

  getBySlug(slug: string): Observable<OrchestratorAgent> {
    return this.http
      .get<unknown>(`${this.base}/orchestrator-agents/slug/${encodeURIComponent(slug)}`)
      .pipe(map((row) => mapOrchestratorAgent(row as Record<string, unknown>)));
  }

  create(payload: OrchestratorAgentPayload): Observable<OrchestratorAgent> {
    return this.http
      .post<unknown>(`${this.base}/orchestrator-agents`, this.toApiPayload(payload))
      .pipe(map((row) => mapOrchestratorAgent(row as Record<string, unknown>)));
  }

  update(
    id: string,
    payload: Partial<OrchestratorAgentPayload>,
  ): Observable<OrchestratorAgent> {
    return this.http
      .patch<unknown>(`${this.base}/orchestrator-agents/${encodeURIComponent(id)}`, this.toApiPayload(payload))
      .pipe(map((row) => mapOrchestratorAgent(row as Record<string, unknown>)));
  }

  private toApiPayload(payload: Partial<OrchestratorAgentPayload>): Record<string, unknown> {
    return {
      name: payload.name,
      description: payload.description,
      slug: payload.slug,
      system_prompt: payload.systemPrompt,
      sub_agent_ids: payload.subAgentIds,
      enabled: payload.enabled,
      chat_model_provider: payload.chatModelProvider,
      model_name: payload.modelName,
    };
  }
}
