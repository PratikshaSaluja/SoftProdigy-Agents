import {
  ChangeDetectionStrategy,
  Component,
  inject,
  signal,
} from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import {
  MAT_DIALOG_DATA,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { ClientService } from '../../services/client.service';
import type { Memory, MemorySourceKind } from '../../models/memory.model';

const inputClass =
  'w-full rounded-lg border border-neutral-200 bg-white px-3 py-2 text-sm outline-none transition-colors placeholder:text-neutral-400 focus:border-blue-500 focus:ring-1 focus:ring-blue-500 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100 dark:placeholder:text-neutral-500 dark:focus:border-blue-400';

const labelClass = 'block text-sm font-medium text-neutral-700 dark:text-neutral-300';

const errorClass = 'mt-1 text-xs text-red-500';

const SOURCE_KINDS: { value: MemorySourceKind; label: string }[] = [
  { value: 'text', label: 'Plain text note' },
  { value: 'google_sheet', label: 'Google Sheet (id or URL)' },
  { value: 'google_doc', label: 'Google Doc (id or URL)' },
  { value: 'web_link', label: 'Web page (https URL)' },
];

function formatMemorySaveError(err: unknown): string {
  const fallback =
    'Could not save memory. Check your connection, Google sign-in for Sheets/Docs, and try again.';
  if (typeof err !== 'object' || err === null) {
    return fallback;
  }
  const body = (err as { error?: unknown }).error;
  if (typeof body !== 'object' || body === null || !('detail' in body)) {
    return fallback;
  }
  const detail = (body as { detail: unknown }).detail;
  if (typeof detail === 'string') {
    return detail;
  }
  if (Array.isArray(detail)) {
    const parts = detail.map((item) => {
      if (typeof item === 'object' && item !== null && 'msg' in item) {
        return String((item as { msg: unknown }).msg);
      }
      return JSON.stringify(item);
    });
    return parts.join(' ') || fallback;
  }
  return fallback;
}

export interface MemoryAddDialogData {
  clientId: string;
}

@Component({
  selector: 'memory-add-dialog',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ReactiveFormsModule, MatButtonModule, MatDialogModule],
  template: `
    <h2 mat-dialog-title class="!text-lg !font-semibold" id="memory-add-title">
      Add memory
    </h2>

    <mat-dialog-content>
      <p class="text-sm text-neutral-500 dark:text-neutral-400">
        Your entry is stored as entered and indexed for search. Google Sheets and Docs require
        <strong class="font-medium text-neutral-600 dark:text-neutral-300">Sign in with Google</strong> in SP Agents
        (same as Chats) so we can read the file.
      </p>
      <form
        [formGroup]="form"
        (ngSubmit)="submit()"
        id="memory-add-form"
        class="flex flex-col gap-4 pt-4"
        aria-labelledby="memory-add-title"
      >
        <div>
          <label [class]="labelClass" for="memory-source-kind">Source <span class="text-red-500">*</span></label>
          <select
            id="memory-source-kind"
            [class]="inputClass"
            formControlName="source_kind"
            aria-required="true"
          >
            @for (opt of sourceKinds; track opt.value) {
              <option [value]="opt.value">{{ opt.label }}</option>
            }
          </select>
        </div>

        <div>
          <label [class]="labelClass" for="memory-source-ref">
            {{ refLabel() }} <span class="text-red-500">*</span>
          </label>
          <textarea
            id="memory-source-ref"
            [class]="inputClass + ' min-h-[120px] resize-y'"
            formControlName="source_ref"
            [attr.placeholder]="refPlaceholder()"
            rows="5"
            aria-required="true"
          ></textarea>
          @if (submitted() && form.controls.source_ref.invalid) {
            <p [class]="errorClass">This field is required.</p>
          }
        </div>

        <div>
          <label [class]="labelClass" for="memory-tags">Tags (optional)</label>
          <input
            id="memory-tags"
            [class]="inputClass"
            formControlName="tagsRaw"
            placeholder="comma-separated, e.g. q1-planning, legal"
            autocomplete="off"
          />
        </div>

        @if (errorMsg()) {
          <p [class]="errorClass" role="alert">{{ errorMsg() }}</p>
        }
      </form>
    </mat-dialog-content>

    <mat-dialog-actions align="end" class="!px-6 !pb-4">
      <button mat-button type="button" (click)="close()">Cancel</button>
      <button
        mat-flat-button
        color="primary"
        type="submit"
        form="memory-add-form"
        [disabled]="saving()"
      >
        @if (saving()) {
          Saving…
        } @else {
          Save memory
        }
      </button>
    </mat-dialog-actions>
  `,
})
export class MemoryAddDialog {
  readonly sourceKinds = SOURCE_KINDS;
  readonly labelClass = labelClass;
  readonly inputClass = inputClass;
  readonly errorClass = errorClass;

  private fb = inject(FormBuilder);
  private ref = inject(MatDialogRef<MemoryAddDialog, Memory | null>);
  private data = inject<MemoryAddDialogData>(MAT_DIALOG_DATA);
  private clientSvc = inject(ClientService);

  submitted = signal(false);
  saving = signal(false);
  errorMsg = signal<string | null>(null);

  form = this.fb.nonNullable.group({
    source_kind: this.fb.nonNullable.control<MemorySourceKind>('text', [Validators.required]),
    source_ref: ['', [Validators.required, Validators.minLength(1)]],
    tagsRaw: [''],
  });

  refLabel(): string {
    const k = this.form.getRawValue().source_kind;
    switch (k) {
      case 'google_sheet':
        return 'Spreadsheet id or URL';
      case 'google_doc':
        return 'Document id or URL';
      case 'web_link':
        return 'Page URL';
      default:
        return 'Note';
    }
  }

  refPlaceholder(): string {
    const k = this.form.getRawValue().source_kind;
    switch (k) {
      case 'google_sheet':
        return 'https://docs.google.com/spreadsheets/d/... or spreadsheet id';
      case 'google_doc':
        return 'https://docs.google.com/document/d/... or document id';
      case 'web_link':
        return 'https://…';
      default:
        return 'What should SP Agents remember about this client?';
    }
  }

  close(): void {
    this.ref.close(null);
  }

  submit(): void {
    this.submitted.set(true);
    this.errorMsg.set(null);
    if (this.form.invalid || this.saving()) {
      return;
    }
    const { source_kind, source_ref, tagsRaw } = this.form.getRawValue();
    const tags = (tagsRaw ?? '')
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    this.saving.set(true);
    this.clientSvc
      .writeMemory({
        client_id: this.data.clientId,
        source_kind,
        source_ref: source_ref.trim(),
        agent_id: 'manual',
        tags,
        source: 'manual',
      })
      .subscribe({
        next: (memory) => {
          this.saving.set(false);
          this.ref.close(memory);
        },
        error: (err: unknown) => {
          this.saving.set(false);
          this.errorMsg.set(formatMemorySaveError(err));
        },
      });
  }
}
