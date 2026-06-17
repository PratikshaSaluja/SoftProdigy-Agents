import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { Router, RouterLink } from '@angular/router';
import { WorkflowService } from '../services/workflow.service';

@Component({
  selector: 'create-workflow',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    RouterLink,
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatIconModule,
  ],
  template: `
    <div class="@container mx-auto flex w-full max-w-4xl flex-auto flex-col gap-6 px-6 pt-2 pb-10 lg:p-10 lg:pb-12 lg:pt-8">
      <a class="inline-flex items-center gap-1 text-sm text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100" routerLink="/admin/workflows">
        <mat-icon class="icon-size-4" svgIcon="arrow-left" />
        All workflows
      </a>

      <mat-card appearance="outlined" class="p-5">
        <form [formGroup]="form" class="flex flex-col gap-4" (ngSubmit)="onSubmit()">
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
          @if (error()) {
            <p class="text-sm text-red-600 dark:text-red-400">{{ error() }}</p>
          }
          <div class="flex justify-end">
            <button mat-flat-button color="primary" type="submit" [disabled]="saving() || form.invalid">
              Create workflow
            </button>
          </div>
        </form>
      </mat-card>
    </div>
  `,
})
export default class CreateWorkflow {
  private fb = inject(FormBuilder);
  private workflowService = inject(WorkflowService);
  private router = inject(Router);

  saving = signal(false);
  error = signal<string | null>(null);

  form = this.fb.nonNullable.group({
    name: ['', Validators.required],
    slug: ['', [Validators.required, Validators.pattern(/^[a-z0-9]+(?:-[a-z0-9]+)*$/)]],
    description: [''],
  });

  onSubmit(): void {
    if (this.form.invalid) return;
    this.saving.set(true);
    this.error.set(null);
    const { name, slug, description } = this.form.getRawValue();
    this.workflowService
      .create({ name, slug, description, enabled: true })
      .subscribe({
        next: (workflow) => {
          void this.router.navigate(['/admin/workflows', workflow.slug]);
        },
        error: (err: Error) => {
          this.error.set(err.message ?? 'Failed to create workflow');
          this.saving.set(false);
        },
      });
  }
}
