import {
  ChangeDetectionStrategy,
  Component,
  inject,
  OnInit,
  output,
  signal,
} from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import type { Client } from '../../models/client.model';

const inputClass =
  'w-full rounded-lg border border-neutral-200 bg-white px-3 py-2 text-sm outline-none transition-colors placeholder:text-neutral-400 focus:border-blue-500 focus:ring-1 focus:ring-blue-500 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100 dark:placeholder:text-neutral-500 dark:focus:border-blue-400';

const labelClass = 'block text-sm font-medium text-neutral-700 dark:text-neutral-300';

const errorClass = 'mt-1 text-xs text-red-500';

export interface ClientFormDialogData {
  client?: Client | null;
}

@Component({
  selector: 'client-form',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ReactiveFormsModule, MatButtonModule, MatDialogModule],
  template: `
    <h2 mat-dialog-title class="!text-lg !font-semibold">
      {{ editMode ? 'Edit client' : 'New client' }}
    </h2>

    <mat-dialog-content>
      <form [formGroup]="form" (ngSubmit)="submit()" id="client-form" class="flex flex-col gap-4 pt-1">
        <!-- Name -->
        <div>
          <label [class]="labelClass">Client name <span class="text-red-500">*</span></label>
          <input
            [class]="inputClass"
            formControlName="name"
            placeholder="Goldwater Thompson"
            autocomplete="off"
          />
          @if (submitted() && form.controls.name.invalid) {
            <p [class]="errorClass">Name is required.</p>
          }
        </div>

        <!-- Slug -->
        <div>
          <label [class]="labelClass">Slug <span class="text-red-500">*</span></label>
          <input
            [class]="inputClass"
            formControlName="slug"
            placeholder="goldwater-thompson"
            autocomplete="off"
          />
          <p class="mt-1 text-xs text-neutral-400">Lowercase, hyphens only — used for the Discord channel name.</p>
          @if (submitted() && form.controls.slug.invalid) {
            <p [class]="errorClass">Slug is required and must be lowercase letters, numbers, and hyphens only.</p>
          }
        </div>

        <!-- Industry -->
        <div>
          <label [class]="labelClass">Industry</label>
          <input
            [class]="inputClass"
            formControlName="industry"
            placeholder="Legal"
          />
        </div>

        <!-- Account manager -->
        <div>
          <label [class]="labelClass">Account manager</label>
          <input
            [class]="inputClass"
            formControlName="account_manager"
            placeholder="Dale"
          />
        </div>

        <!-- Contract value -->
        <div>
          <label [class]="labelClass">Contract value (annual)</label>
          <input
            [class]="inputClass"
            type="number"
            formControlName="contract_value"
            placeholder="12000"
          />
        </div>

        <!-- Status (edit only) -->
        @if (editMode) {
          <div>
            <label [class]="labelClass">Status</label>
            <select [class]="inputClass" formControlName="status">
              <option value="active">Active</option>
              <option value="at-risk">At Risk</option>
              <option value="churned">Churned</option>
            </select>
          </div>
        }
      </form>
    </mat-dialog-content>

    <mat-dialog-actions align="end">
      <button mat-button type="button" (click)="cancelled.emit()">Cancel</button>
      <button
        mat-flat-button
        color="primary"
        type="submit"
        form="client-form"
        [disabled]="saving()"
      >
        {{ saving() ? 'Saving…' : editMode ? 'Save changes' : 'Create client' }}
      </button>
    </mat-dialog-actions>
  `,
})
export class ClientForm implements OnInit {
  saved = output<Record<string, unknown>>();
  cancelled = output<void>();

  saving = signal(false);
  submitted = signal(false);

  protected readonly inputClass = inputClass;
  protected readonly labelClass = labelClass;
  protected readonly errorClass = errorClass;

  protected editMode = false;

  private fb = inject(FormBuilder);
  private readonly dialogData = inject<ClientFormDialogData | null>(
    MAT_DIALOG_DATA,
    { optional: true },
  );

  form = this.fb.nonNullable.group({
    name: ['', Validators.required],
    slug: ['', [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)]],
    industry: [''],
    account_manager: [''],
    contract_value: [null as number | null],
    status: ['active'],
  });

  ngOnInit(): void {
    const c = this.dialogData?.client;
    this.editMode = !!c;
    if (c) {
      this.form.patchValue({
        name: c.name,
        slug: c.slug,
        industry: c.industry ?? '',
        account_manager: c.accountManager ?? '',
        contract_value: c.contractValue ?? null,
        status: c.status,
      });
    }
  }

  submit(): void {
    this.submitted.set(true);
    if (this.form.invalid) return;
    this.saving.set(true);
    const raw = this.form.getRawValue();
    const payload: Record<string, unknown> = { name: raw.name, slug: raw.slug };
    if (raw.industry) payload['industry'] = raw.industry;
    if (raw.account_manager) payload['account_manager'] = raw.account_manager;
    if (raw.contract_value != null) payload['contract_value'] = raw.contract_value;
    if (this.editMode) payload['status'] = raw.status;
    this.saved.emit(payload);
    this.saving.set(false);
  }
}
