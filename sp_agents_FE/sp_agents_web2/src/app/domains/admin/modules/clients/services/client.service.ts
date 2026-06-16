import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { map, Observable } from 'rxjs';
import { AuthService } from '@/app/core/auth/auth.service';
import { environment } from '@/environments/environment';
import type { Client, ClientIntegrations, ClientStatus } from '../models/client.model';
import type {
  Memory,
  MemoryRagResponse,
  MemoryRagSource,
  MemoryWritePayload,
} from '../models/memory.model';

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapClient(raw: Record<string, any>): Client {
  return {
    id: String(raw['id'] ?? ''),
    name: String(raw['name'] ?? ''),
    slug: String(raw['slug'] ?? ''),
    industry: raw['industry'] ?? undefined,
    status: (raw['status'] ?? 'active') as ClientStatus,
    accountManager: raw['account_manager'] ?? undefined,
    contractValue: raw['contract_value'] ?? undefined,
    discordChannelId: raw['discord_channel_id'] ?? undefined,
    integrations: (raw['integrations'] ?? {}) as ClientIntegrations,
    createdAt: raw['created_at'] ?? undefined,
  };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapMemoryRagSource(raw: Record<string, any>): MemoryRagSource {
  return {
    id: String(raw['id'] ?? ''),
    clientId: String(raw['client_id'] ?? ''),
    type: (raw['type'] as Memory['type']) ?? 'context',
    sourceKind: raw['source_kind'] as MemoryRagSource['sourceKind'],
    sourceRef: raw['source_ref'] != null ? String(raw['source_ref']) : undefined,
    score: raw['score'] ?? undefined,
    contentSnippet: String(raw['content_snippet'] ?? ''),
  };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapMemory(raw: Record<string, any>): Memory {
  const sourceRef = raw['source_ref'] != null ? String(raw['source_ref']).trim() : '';
  const legacyContent = String(raw['content'] ?? '').trim();
  return {
    id: String(raw['id'] ?? ''),
    clientId: String(raw['client_id'] ?? ''),
    type: (raw['type'] as Memory['type']) ?? 'context',
    sourceKind: raw['source_kind'] as Memory['sourceKind'],
    sourceRef: sourceRef || undefined,
    content: sourceRef || legacyContent,
    agentId: String(raw['agent_id'] ?? ''),
    tags: Array.isArray(raw['tags']) ? raw['tags'] : [],
    source: raw['source'] ?? 'manual',
    createdAt: raw['created_at'] ?? undefined,
    score: raw['score'] ?? undefined,
    chunkCount:
      raw['chunk_count'] != null ? Number(raw['chunk_count']) : undefined,
  };
}

@Injectable({ providedIn: 'root' })
export class ClientService {
  private http = inject(HttpClient);
  private auth = inject(AuthService);
  private base = `${environment.apiBaseUrl}/clients`;
  private memoriesBase = `${environment.apiBaseUrl}/memories`;

  /** Paginated list; default page size 10. Pass ``cursor`` from the previous response's ``nextCursor``. */
  list(options?: {
    limit?: number;
    cursor?: string | null;
  }): Observable<{ items: Client[]; nextCursor: string | null }> {
    let params = new HttpParams().set('limit', String(options?.limit ?? 10));
    if (options?.cursor) {
      params = params.set('cursor', options.cursor);
    }
    return this.http
      .get<{
        items: Record<string, unknown>[];
        next_cursor: string | null;
      }>(this.base, { params })
      .pipe(
        map((body) => ({
          items: body.items.map(mapClient),
          nextCursor: body.next_cursor,
        })),
      );
  }

  get(id: string): Observable<Client> {
    return this.http
      .get<Record<string, unknown>>(`${this.base}/${id}`)
      .pipe(map(mapClient));
  }

  create(payload: {
    name: string;
    slug: string;
    industry?: string;
    account_manager?: string;
    contract_value?: number;
    integrations?: ClientIntegrations;
  }): Observable<Client> {
    return this.http
      .post<Record<string, unknown>>(this.base, payload)
      .pipe(map(mapClient));
  }

  update(
    id: string,
    payload: Partial<{
      name: string;
      slug: string;
      industry: string;
      account_manager: string;
      contract_value: number;
      status: ClientStatus;
      integrations: ClientIntegrations;
    }>,
  ): Observable<Client> {
    return this.http
      .patch<Record<string, unknown>>(`${this.base}/${id}`, payload)
      .pipe(map(mapClient));
  }

  delete(id: string): Observable<void> {
    return this.http.delete<void>(`${this.base}/${id}`);
  }

  listMemories(clientId: string, limit = 50): Observable<Memory[]> {
    return this.http
      .get<Record<string, unknown>[]>(
        `${this.memoriesBase}/client/${clientId}?limit=${limit}`,
      )
      .pipe(map((rows) => rows.map(mapMemory)));
  }

  searchMemories(clientId: string, query: string, topK = 10): Observable<Memory[]> {
    return this.http
      .post<Record<string, unknown>[]>(`${this.memoriesBase}/search`, {
        client_id: clientId,
        query,
        top_k: topK,
      })
      .pipe(map((rows) => rows.map(mapMemory)));
  }

  /** RAG: semantic retrieval + grounded answer (same scope rules as search). */
  ragMemories(options: {
    query: string;
    clientId?: string;
    allAccessibleClients?: boolean;
    topK?: number;
  }): Observable<MemoryRagResponse> {
    const body: Record<string, unknown> = {
      query: options.query,
      top_k: options.topK ?? 8,
      all_accessible_clients: options.allAccessibleClients === true,
    };
    if (options.clientId?.trim()) {
      body['client_id'] = options.clientId.trim();
    }
    return this.http
      .post<Record<string, unknown>>(`${this.memoriesBase}/rag`, body)
      .pipe(
        map((raw) => ({
          answer: String(raw['answer'] ?? ''),
          sources: Array.isArray(raw['sources'])
            ? (raw['sources'] as Record<string, unknown>[]).map(mapMemoryRagSource)
            : [],
          retrievalCount: Number(raw['retrieval_count'] ?? 0),
        })),
      );
  }

  writeMemory(payload: MemoryWritePayload): Observable<Memory> {
    return this.http
      .post<Record<string, unknown>>(this.memoriesBase, payload)
      .pipe(map(mapMemory));
  }

  deleteMemory(clientId: string, memoryId: string): Observable<void> {
    return this.http.delete<void>(
      `${this.memoriesBase}/client/${clientId}/memory/${memoryId}`,
    );
  }
}
