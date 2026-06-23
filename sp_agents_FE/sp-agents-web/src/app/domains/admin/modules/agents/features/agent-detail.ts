import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import { RouterLink } from '@angular/router';
import { switchMap } from 'rxjs';
import { SeoBriefAgent } from '@/app/domains/admin/modules/agents/features/seo-brief-agent';
import type { Agent } from '@/app/domains/admin/modules/chats/models/agent.model';
import { ChatService } from '@/app/domains/admin/modules/chats/services/chat.service';

type ModelChoice = { id: string; label: string };

const CLAUDE_MODELS: ModelChoice[] = [
  { id: 'claude-opus-4-6', label: 'Claude Opus 4' },
  { id: 'claude-sonnet-4-20250514', label: 'Claude Sonnet 4' },
  { id: 'claude-3-5-sonnet-20241022', label: 'Claude 3.5 Sonnet' },
  { id: 'claude-3-haiku-20240307', label: 'Claude 3 Haiku' },
];

const OPENAI_MODELS: ModelChoice[] = [
  { id: 'gpt-4o-mini', label: 'GPT-4o mini' },
  { id: 'gpt-4o', label: 'GPT-4o' },
  { id: 'gpt-4-turbo', label: 'GPT-4 Turbo' },
  { id: 'o1-mini', label: 'o1-mini' },
];

const MODELS_BY_PROVIDER: Record<'claude' | 'openai', ModelChoice[]> = {
  claude: CLAUDE_MODELS,
  openai: OPENAI_MODELS,
};

function normalizeProvider(raw: string | undefined): 'claude' | 'openai' {
  const p = (raw ?? 'claude').toLowerCase();
  if (p === 'openai' || p === 'chatgpt') {
    return 'openai';
  }
  return 'claude';
}

function modelChoicesForProvider(
  provider: 'claude' | 'openai',
  currentModel: string,
): ModelChoice[] {
  const base = MODELS_BY_PROVIDER[provider];
  if (currentModel && !base.some((o) => o.id === currentModel)) {
    return [
      { id: currentModel, label: `${currentModel} (current)` },
      ...base,
    ];
  }
  return base;
}

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'agent-detail',
  imports: [
    RouterLink,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    SeoBriefAgent,
  ],
  template: `
    <div
      class="@container mx-auto flex w-full max-w-4xl flex-auto flex-col gap-6 px-6 pt-2 pb-10 lg:p-10 lg:pb-12 lg:pt-8"
    >
      <a
        class="inline-flex items-center gap-1 text-sm text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100"
        routerLink="/admin/sub-agents"
      >
        <mat-icon class="icon-size-4" svgIcon="arrow-left" />
        All sub-agents
      </a>

      @if (displayAgent() === undefined) {
        <div class="flex justify-center py-16">
          <mat-progress-spinner mode="indeterminate" diameter="36" />
        </div>
      } @else if (displayAgent() === null) {
        <div class="text-neutral-500">Agent not found.</div>
      } @else if (displayAgent(); as a) {
        <div class="flex flex-col gap-1">
          <div class="text-xl font-semibold tracking-tighter sm:text-2xl">
            {{ a.name }}
            @if (a.disabled) {
              <span class="ml-2 text-base font-normal text-neutral-400">
                (disabled)
              </span>
            }
          </div>
          <div class="text-neutral-500">
            {{ a.description }}
          </div>
          @if (a.config?.modelName) {
            <div class="text-xs text-neutral-400">
              Model: {{ a.config?.chatModelProvider }} · {{ a.config?.modelName }}
            </div>
          }
        </div>

        <section
          class="flex flex-col gap-4 rounded-xl border border-neutral-200 bg-neutral-50/80 p-4 dark:border-neutral-800 dark:bg-neutral-900/40"
          [attr.aria-busy]="modelSaving()"
        >
          <h2 class="text-sm font-medium text-neutral-800 dark:text-neutral-200">
            Language model
          </h2>
          <p class="text-sm text-neutral-600 dark:text-neutral-400">
            Chooses which API runs this agent in Chats. Requires matching keys on the
            server (<code class="rounded bg-neutral-200/80 px-1 py-px text-xs dark:bg-neutral-800"
              >ANTHROPIC_API_KEY</code
            >
            or
            <code class="rounded bg-neutral-200/80 px-1 py-px text-xs dark:bg-neutral-800"
              >OPENAI_API_KEY</code
            >).
          </p>
          @if (modelError()) {
            <div
              class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-100"
              role="alert"
            >
              {{ modelError() }}
            </div>
          }
          <div class="flex flex-col gap-4 sm:flex-row sm:flex-wrap">
            <mat-form-field
              appearance="outline"
              class="w-full sm:w-56"
              subscriptSizing="dynamic"
            >
              <mat-label id="agent-llm-provider-label">Provider</mat-label>
              <mat-select
                [value]="normalizeProvider(a.config?.chatModelProvider)"
                [disabled]="modelSaving()"
                aria-labelledby="agent-llm-provider-label"
                (selectionChange)="onProviderChange(a, $event.value)"
              >
                <mat-option value="claude">Anthropic (Claude)</mat-option>
                <mat-option value="openai">OpenAI</mat-option>
              </mat-select>
            </mat-form-field>
            <mat-form-field
              appearance="outline"
              class="min-w-0 flex-1 sm:max-w-xs"
              subscriptSizing="dynamic"
            >
              <mat-label id="agent-llm-model-label">Model</mat-label>
              <mat-select
                [value]="effectiveModelId(a)"
                [disabled]="modelSaving()"
                aria-labelledby="agent-llm-model-label"
                (selectionChange)="onModelChange(a, $event.value)"
              >
                @for (
                  opt of modelChoicesForProvider(
                    normalizeProvider(a.config?.chatModelProvider),
                    a.config?.modelName ?? ''
                  );
                  track opt.id
                ) {
                  <mat-option [value]="opt.id">{{ opt.label }}</mat-option>
                }
              </mat-select>
            </mat-form-field>
            @if (modelSaving()) {
              <div class="flex items-center justify-center sm:pt-2">
                <mat-progress-spinner mode="indeterminate" diameter="28" />
              </div>
            }
          </div>
        </section>

        @switch (slug()) {
          @case ('seo-brief') {
            @if (a.enabled !== false) {
              <seo-brief-agent />
            } @else {
              <p class="text-neutral-500">
                This agent is disabled in Firestore. Enable it in the
                <code class="rounded bg-neutral-100 px-1.5 py-0.5 text-sm dark:bg-neutral-800"
                  >agents/seo_brief</code
                >
                document to use this flow.
              </p>
            }
          }
          @case ('sheets') {
            <div class="flex flex-col gap-4 text-neutral-600 dark:text-neutral-400">
              <p>
                Use this agent from <strong>Chats</strong>. Sign in with Google there so it can
                access your spreadsheets.
              </p>
              <a
                mat-flat-button
                color="primary"
                routerLink="/admin/chats/new"
                [queryParams]="{ agent: 'sheets' }"
                class="w-fit"
              >
                Open in Chats
              </a>
            </div>
          }
          @case ('asana') {
            <div class="flex flex-col gap-4 text-neutral-600 dark:text-neutral-400">
              <p>
                Use this agent from <strong>Chats</strong>. The server must have
                <code class="rounded bg-neutral-100 px-1.5 py-0.5 text-sm dark:bg-neutral-800"
                  >ASANA_ACCESS_TOKEN</code
                >
                configured.
              </p>
              <a
                mat-flat-button
                color="primary"
                routerLink="/admin/chats/new"
                [queryParams]="{ agent: 'asana' }"
                class="w-fit"
              >
                Open in Chats
              </a>
            </div>
          }
          @default {
            <div class="text-neutral-500">Open this agent from Chats.</div>
          }
        }
      }
    </div>
  `,
})
export default class AgentDetail {
  readonly slug = input.required<string>();
  private chat = inject(ChatService);

  protected readonly normalizeProvider = normalizeProvider;
  protected readonly modelChoicesForProvider = modelChoicesForProvider;

  private readonly localAgent = signal<Agent | null>(null);
  protected readonly modelSaving = signal(false);
  protected readonly modelError = signal<string | null>(null);

  private readonly fetchedAgent = toSignal(
    toObservable(this.slug).pipe(
      switchMap((s) => this.chat.getAgentBySlug(s)),
    ),
    { initialValue: undefined },
  );

  constructor() {
    effect(() => {
      this.slug();
      untracked(() => {
        this.localAgent.set(null);
        this.modelError.set(null);
      });
    });
  }

  /** Resolved agent after optional local PATCH (so selects update without refetch). */
  readonly displayAgent = computed(() => this.localAgent() ?? this.fetchedAgent());

  protected effectiveModelId(agentRow: Agent): string {
    const raw = (agentRow.config?.modelName ?? '').trim();
    if (raw) {
      return raw;
    }
    const p = normalizeProvider(agentRow.config?.chatModelProvider);
    return MODELS_BY_PROVIDER[p][0].id;
  }

  protected onProviderChange(agentRow: Agent, provider: string): void {
    const p = normalizeProvider(provider);
    const prevModel = (agentRow.config?.modelName ?? '').trim();
    const options = MODELS_BY_PROVIDER[p];
    const stillValid = options.some((o) => o.id === prevModel);
    const model = stillValid ? prevModel : options[0].id;
    const currentP = normalizeProvider(agentRow.config?.chatModelProvider);
    if (currentP === p && prevModel === model) {
      return;
    }
    this.persistModelConfig(agentRow, p, model);
  }

  protected onModelChange(agentRow: Agent, model: string): void {
    const p = normalizeProvider(agentRow.config?.chatModelProvider);
    if ((agentRow.config?.modelName ?? '') === model) {
      return;
    }
    this.persistModelConfig(agentRow, p, model);
  }

  private persistModelConfig(
    agentRow: Agent,
    provider: 'claude' | 'openai',
    model: string,
  ): void {
    this.modelSaving.set(true);
    this.modelError.set(null);
    this.chat
      .updateAgent(agentRow.id, {
        chatModelProvider: provider,
        modelName: model,
      })
      .subscribe({
        next: (updated) => {
          this.localAgent.set(updated);
          this.modelSaving.set(false);
        },
        error: () => {
          this.modelError.set('Could not save model settings. Try again.');
          this.modelSaving.set(false);
        },
      });
  }
}
