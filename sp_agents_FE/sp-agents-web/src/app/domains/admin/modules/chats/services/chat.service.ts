import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { catchError, map, Observable, of } from 'rxjs';
import { environment } from '@/environments/environment';
import type { Agent } from '../models/agent.model';
import type { Conversation } from '../models/conversation.model';
import type { Message } from '../models/message.model';

/**
 * The FastAPI backend returns Firestore documents with snake_case field names.
 * These mappers convert them to the camelCase TypeScript models used in the UI.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapAgent(raw: Record<string, any>): Agent {
  const enabled = raw['enabled'] !== false;
  const cfg = raw['config'] as Record<string, unknown> | undefined;
  return {
    id: String(raw['id'] ?? ''),
    type:
      raw['type'] === 'orchestrator'
        ? 'orchestrator'
        : raw['type'] === 'system'
          ? 'system'
          : 'sub_agent',
    name: String(raw['name'] ?? ''),
    description: String(raw['description'] ?? ''),
    enabled,
    disabled: !enabled,
    slug: raw['slug'] != null ? String(raw['slug']) : undefined,
    icon: raw['icon'] != null ? String(raw['icon']) : undefined,
    sortOrder:
      typeof raw['sort_order'] === 'number' ? raw['sort_order'] : undefined,
    config:
      cfg && typeof cfg === 'object'
        ? {
            chatModelProvider: String(
              cfg['chat_model_provider'] ?? 'claude',
            ),
            modelName: String(cfg['model_name'] ?? ''),
          }
        : undefined,
  };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapConversation(raw: any): Conversation {
  return {
    id: raw.id,
    title: raw.title,
    agentId: raw.agent_id ?? null,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapMessage(raw: any): Message {
  return {
    id: raw.id,
    conversationId: raw.conversation_id,
    role: raw.role,
    content: raw.content,
    agentId: raw.agent_id,
    createdAt: raw.created_at,
  };
}

@Injectable({ providedIn: 'root' })
export class ChatService {
  private http = inject(HttpClient);
  private base = environment.apiBaseUrl.replace(/\/$/, '');

  getAgents(): Observable<Agent[]> {
    return this.http.get<unknown[]>(`${this.base}/chat/agents`).pipe(
      map((list) =>
        list.map((row) => mapAgent(row as Record<string, unknown>)),
      ),
    );
  }

  /** Single agent by URL slug (e.g. `seo-brief`, `sheets`). */
  getAgentBySlug(slug: string): Observable<Agent | null> {
    return this.http
      .get<unknown>(
        `${this.base}/chat/agents/slug/${encodeURIComponent(slug)}`,
      )
      .pipe(
        map((row) => mapAgent(row as Record<string, unknown>)),
        catchError(() => of(null)),
      );
  }

  /**
   * Partial update for an agent: `enabled` and/or LLM config in Firestore (`agents/{id}`).
   */
  updateAgent(
    agentId: string,
    patch: {
      enabled?: boolean;
      chatModelProvider?: string;
      modelName?: string;
    },
  ): Observable<Agent> {
    const body: Record<string, unknown> = {};
    if (patch.enabled !== undefined) {
      body['enabled'] = patch.enabled;
    }
    if (patch.chatModelProvider !== undefined) {
      body['chat_model_provider'] = patch.chatModelProvider;
    }
    if (patch.modelName !== undefined) {
      body['model_name'] = patch.modelName;
    }
    return this.http
      .patch<unknown>(
        `${this.base}/chat/agents/${encodeURIComponent(agentId)}`,
        body,
      )
      .pipe(map((row) => mapAgent(row as Record<string, unknown>)));
  }

  /** Persist enable/disable in Firestore (`agents/{id}.enabled`). */
  setAgentEnabled(agentId: string, enabled: boolean): Observable<Agent> {
    return this.updateAgent(agentId, { enabled });
  }

  /** Paginated list; default page size 10. Pass ``cursor`` from the previous response's ``nextCursor``. */
  getConversations(options?: {
    limit?: number;
    cursor?: string | null;
  }): Observable<{ items: Conversation[]; nextCursor: string | null }> {
    let params = new HttpParams().set('limit', String(options?.limit ?? 10));
    if (options?.cursor) {
      params = params.set('cursor', options.cursor);
    }
    return this.http
      .get<{
        items: unknown[];
        next_cursor: string | null;
      }>(`${this.base}/chat/conversations`, { params })
      .pipe(
        map((body) => ({
          items: body.items.map((row) => mapConversation(row)),
          nextCursor: body.next_cursor,
        })),
      );
  }

  createConversation(): Observable<Conversation> {
    return this.http
      .post<unknown>(`${this.base}/chat/conversations`, {})
      .pipe(map(mapConversation));
  }

  getMessages(conversationId: string): Observable<Message[]> {
    return this.http
      .get<unknown[]>(
        `${this.base}/chat/conversations/${conversationId}/messages`,
      )
      .pipe(map((list) => list.map(mapMessage)));
  }

  updateTitle(conversationId: string, title: string): Observable<void> {
    return this.http.patch<void>(
      `${this.base}/chat/conversations/${conversationId}`,
      { title },
    );
  }

  deleteConversation(conversationId: string): Observable<void> {
    return this.http.delete<void>(
      `${this.base}/chat/conversations/${conversationId}`,
    );
  }

  deleteAllConversations(): Observable<void> {
    return this.http.delete<void>(`${this.base}/chat/conversations`);
  }
}
