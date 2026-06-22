import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { map } from 'rxjs/operators';
import { AuthService } from '@/app/core/auth';
import { environment } from '@/environments/environment';
import type {
  Workflow,
  WorkflowDefinition,
  WorkflowPayload,
  WorkflowSseEvent,
} from '../models/workflow.model';

function mapDefinition(raw: Record<string, unknown> | undefined): WorkflowDefinition {
  const def = raw ?? {};
  const viewportRaw = (def['viewport'] ?? {}) as Record<string, unknown>;
  const nodesRaw = Array.isArray(def['nodes']) ? def['nodes'] : [];
  const edgesRaw = Array.isArray(def['edges']) ? def['edges'] : [];
  return {
    viewport: {
      x: Number(viewportRaw['x'] ?? 0),
      y: Number(viewportRaw['y'] ?? 0),
      zoom: Number(viewportRaw['zoom'] ?? 1),
    },
    nodes: nodesRaw.map((node) => {
      const n = node as Record<string, unknown>;
      const pos = (n['position'] ?? {}) as Record<string, unknown>;
      return {
        id: String(n['id'] ?? ''),
        type: (n['type'] === 'sub_agent' ? 'sub_agent' : 'input') as 'input' | 'sub_agent',
        label: n['label'] != null ? String(n['label']) : undefined,
        subAgentId:
          n['sub_agent_id'] != null ? String(n['sub_agent_id']) : undefined,
        role: n['role'] != null ? String(n['role']) : undefined,
        position: {
          x: Number(pos['x'] ?? 0),
          y: Number(pos['y'] ?? 0),
        },
      };
    }),
    edges: edgesRaw.map((edge) => {
      const e = edge as Record<string, unknown>;
      return {
        id: String(e['id'] ?? ''),
        source: String(e['source'] ?? ''),
        target: String(e['target'] ?? ''),
      };
    }),
  };
}

function mapWorkflow(raw: Record<string, unknown>): Workflow {
  return {
    id: String(raw['id'] ?? ''),
    userId: String(raw['user_id'] ?? ''),
    name: String(raw['name'] ?? ''),
    description: String(raw['description'] ?? ''),
    slug: String(raw['slug'] ?? ''),
    enabled: raw['enabled'] !== false,
    definition: mapDefinition(raw['definition'] as Record<string, unknown> | undefined),
    createdAt: raw['created_at'] != null ? String(raw['created_at']) : undefined,
    updatedAt: raw['updated_at'] != null ? String(raw['updated_at']) : undefined,
  };
}

@Injectable({ providedIn: 'root' })
export class WorkflowService {
  private http = inject(HttpClient);
  private auth = inject(AuthService);
  private base = environment.apiBaseUrl.replace(/\/$/, '');

  list(): Observable<Workflow[]> {
    return this.http.get<unknown[]>(`${this.base}/workflows`).pipe(
      map((rows) => rows.map((row) => mapWorkflow(row as Record<string, unknown>))),
    );
  }

  getBySlug(slug: string): Observable<Workflow> {
    return this.http
      .get<unknown>(`${this.base}/workflows/slug/${encodeURIComponent(slug)}`)
      .pipe(map((row) => mapWorkflow(row as Record<string, unknown>)));
  }

  create(payload: WorkflowPayload): Observable<Workflow> {
    return this.http
      .post<unknown>(`${this.base}/workflows`, this.toApiPayload(payload))
      .pipe(map((row) => mapWorkflow(row as Record<string, unknown>)));
  }

  update(id: string, payload: Partial<WorkflowPayload>): Observable<Workflow> {
    return this.http
      .patch<unknown>(`${this.base}/workflows/${encodeURIComponent(id)}`, this.toApiPayload(payload))
      .pipe(map((row) => mapWorkflow(row as Record<string, unknown>)));
  }

  delete(id: string): Observable<void> {
    return this.http.delete<void>(`${this.base}/workflows/${encodeURIComponent(id)}`);
  }

  execute(workflowId: string, input: string, nodeId?: string): Observable<WorkflowSseEvent> {
    return new Observable<WorkflowSseEvent>((observer) => {
      const controller = new AbortController();

      this.auth
        .getAccessToken()
        .then((token) =>
          fetch(`${this.base}/workflows/${encodeURIComponent(workflowId)}/execute`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              ...(token ? { Authorization: `Bearer ${token}` } : {}),
            },
            body: JSON.stringify({
              input,
              ...(nodeId ? { node_id: nodeId } : {}),
            }),
            signal: controller.signal,
          }),
        )
        .then(async (res) => {
          if (!res.ok || !res.body) {
            let detail = `Request failed (${res.status})`;
            try {
              const body = (await res.json()) as { detail?: string };
              if (body?.detail) detail = body.detail;
            } catch {
              /* ignore */
            }
            observer.error(new Error(detail));
            return;
          }
          const reader = res.body.getReader();
          const decoder = new TextDecoder();
          let buffer = '';

          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split('\n\n');
            buffer = parts.pop() ?? '';
            for (const part of parts) {
              const data = part.replace(/^data:\s*/, '').trim();
              if (!data) continue;
              try {
                observer.next(JSON.parse(data) as WorkflowSseEvent);
              } catch {
                /* skip malformed */
              }
            }
          }
          observer.complete();
        })
        .catch((err: unknown) => {
          if (err instanceof Error && err.name === 'AbortError') {
            observer.next({
              type: 'cancelled',
              node_id: '',
              scope: 'workflow',
              message: 'Execution stopped by user',
            });
            observer.complete();
            return;
          }
          if (err instanceof Error && err.name !== 'AbortError') {
            observer.error(err);
          }
        });

      return () => controller.abort();
    });
  }

  private toApiPayload(payload: Partial<WorkflowPayload>): Record<string, unknown> {
    const body: Record<string, unknown> = {};
    if (payload.name !== undefined) body['name'] = payload.name;
    if (payload.description !== undefined) body['description'] = payload.description;
    if (payload.slug !== undefined) body['slug'] = payload.slug;
    if (payload.enabled !== undefined) body['enabled'] = payload.enabled;
    if (payload.definition !== undefined) {
      body['definition'] = {
        viewport: payload.definition.viewport,
        nodes: payload.definition.nodes.map((node) => ({
          id: node.id,
          type: node.type,
          label: node.label,
          sub_agent_id: node.subAgentId,
          role: node.role,
          position: node.position,
        })),
        edges: payload.definition.edges.map((edge) => ({
          id: edge.id,
          source: edge.source,
          target: edge.target,
        })),
      };
    }
    return body;
  }
}
