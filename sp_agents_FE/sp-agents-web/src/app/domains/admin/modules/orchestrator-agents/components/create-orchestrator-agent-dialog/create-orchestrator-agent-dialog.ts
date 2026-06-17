import {
  ChangeDetectionStrategy,
  Component,
  inject,
  signal,
} from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import {
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { ChatService } from '@/app/domains/admin/modules/chats/services/chat.service';
import type { OrchestratorAgent } from '../../models/orchestrator-agent.model';
import { OrchestratorAgentService } from '../../services/orchestrator-agent.service';

@Component({
  selector: 'create-orchestrator-agent-dialog',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
  ],
  template: `
    <h2 mat-dialog-title class="!text-lg !font-semibold" id="create-agent-title">
      Create agent
    </h2>

    <mat-dialog-content>
      <p class="text-sm text-neutral-500 dark:text-neutral-400">
        Configure a parent agent that orchestrates one or more sub-agents.
      </p>
      <form
        [formGroup]="form"
        (ngSubmit)="onSubmit()"
        id="create-agent-form"
        class="flex flex-col gap-4 pt-4"
        aria-labelledby="create-agent-title"
      >
        <mat-form-field appearance="outline">
          <mat-label>Name</mat-label>
          <input matInput formControlName="name" />
        </mat-form-field>
        <mat-form-field appearance="outline">
          <mat-label>Slug</mat-label>
          <input matInput formControlName="slug" />
        </mat-form-field>
        <mat-form-field appearance="outline">
          <mat-label>Description</mat-label>
          <textarea matInput formControlName="description" rows="2"></textarea>
        </mat-form-field>
        <mat-form-field appearance="outline">
          <mat-label>System prompt</mat-label>
          <textarea matInput formControlName="systemPrompt" rows="4"></textarea>
        </mat-form-field>
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <mat-form-field appearance="outline">
            <mat-label>Model provider</mat-label>
            <mat-select formControlName="chatModelProvider">
              <mat-option value="openai">OpenAI</mat-option>
              <mat-option value="claude">Claude</mat-option>
            </mat-select>
          </mat-form-field>
          <mat-form-field appearance="outline">
            <mat-label>Model</mat-label>
            <input matInput formControlName="modelName" />
          </mat-form-field>
        </div>
        <mat-form-field appearance="outline">
          <mat-label>Sub-agents</mat-label>
          <mat-select formControlName="subAgentIds" multiple>
            @for (agent of subAgents(); track agent.id) {
              @if (agent.enabled !== false) {
                <mat-option [value]="agent.id">{{ agent.name }}</mat-option>
              }
            }
          </mat-select>
        </mat-form-field>
        @if (error()) {
          <p class="text-sm text-red-600 dark:text-red-400" role="alert">{{ error() }}</p>
        }
      </form>
    </mat-dialog-content>

    <mat-dialog-actions align="end" class="!px-6 !pb-4">
      <button mat-button type="button" (click)="close()">Cancel</button>
      <button
        mat-flat-button
        color="primary"
        type="submit"
        form="create-agent-form"
        [disabled]="saving() || form.invalid"
      >
        {{ saving() ? 'Creating…' : 'Create agent' }}
      </button>
    </mat-dialog-actions>
  `,
})
export class CreateOrchestratorAgentDialog {
  private fb = inject(FormBuilder);
  private svc = inject(OrchestratorAgentService);
  private chat = inject(ChatService);
  private ref = inject(MatDialogRef<CreateOrchestratorAgentDialog, OrchestratorAgent | null>);

  protected readonly subAgents = signal<{ id: string; name: string; enabled?: boolean }[]>([]);
  protected readonly saving = signal(false);
  protected readonly error = signal<string | null>(null);

  protected readonly form = this.fb.nonNullable.group({
    name: ['', Validators.required],
    slug: ['', Validators.required],
    description: [''],
    systemPrompt: [
      'You are an orchestration agent. Plan and call the right sub-agents to complete the task.',
      Validators.required,
    ],
    chatModelProvider: ['openai', Validators.required],
    modelName: ['gpt-4o-mini', Validators.required],
    subAgentIds: this.fb.nonNullable.control<string[]>([], Validators.required),
  });

  constructor() {
    this.chat.getAgents().subscribe({
      next: (rows) => this.subAgents.set(rows),
      error: () => this.error.set('Could not load sub-agents.'),
    });
  }

  protected close(): void {
    this.ref.close(null);
  }

  protected onSubmit(): void {
    if (this.form.invalid || this.saving()) return;
    this.saving.set(true);
    this.error.set(null);
    const value = this.form.getRawValue();
    this.svc
      .create({
        name: value.name,
        slug: value.slug,
        description: value.description,
        systemPrompt: value.systemPrompt,
        chatModelProvider: value.chatModelProvider,
        modelName: value.modelName,
        subAgentIds: value.subAgentIds,
        enabled: true,
      })
      .subscribe({
        next: (created) => {
          this.saving.set(false);
          this.ref.close(created);
        },
        error: (err) => {
          this.saving.set(false);
          this.error.set(err?.error?.detail ?? 'Could not create agent.');
        },
      });
  }
}
