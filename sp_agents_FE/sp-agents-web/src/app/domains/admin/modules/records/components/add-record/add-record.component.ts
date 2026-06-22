import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatNativeDateModule } from '@angular/material/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { environment } from '@/environments/environment';

@Component({
  selector: 'app-add-record',
  standalone: true,
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatDatepickerModule,
    MatNativeDateModule,
  ],
  template: `
    <div class="flex h-full min-h-0 flex-1 flex-col overflow-y-auto bg-neutral-50/50 p-6 dark:bg-neutral-950/50">
      <div class="mx-auto w-full max-w-2xl">
        <div class="mb-8">
          <h1 class="text-2xl font-semibold tracking-tight text-neutral-950 dark:text-neutral-50">Add Record</h1>
          <p class="text-sm text-neutral-500 dark:text-neutral-400">
            Create a new event record.
          </p>
        </div>

        <div class="rounded-xl border border-neutral-200 bg-white p-6 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
          <form [formGroup]="recordForm" (ngSubmit)="onSubmit()" class="flex flex-col gap-5">
            <mat-form-field appearance="outline" class="w-full">
              <mat-label>Name</mat-label>
              <input matInput formControlName="name" placeholder="E.g. John Doe" />
              <mat-error *ngIf="recordForm.get('name')?.invalid && recordForm.get('name')?.touched">
                Name is required
              </mat-error>
            </mat-form-field>

            <mat-form-field appearance="outline" class="w-full">
              <mat-label>Date</mat-label>
              <input matInput [matDatepicker]="picker" formControlName="date" placeholder="Choose a date" />
              <mat-datepicker-toggle matIconSuffix [for]="picker"></mat-datepicker-toggle>
              <mat-datepicker #picker></mat-datepicker>
              <mat-error *ngIf="recordForm.get('date')?.invalid && recordForm.get('date')?.touched">
                Date is required
              </mat-error>
            </mat-form-field>

            <mat-form-field appearance="outline" class="w-full">
              <mat-label>Event Type</mat-label>
              <mat-select formControlName="event">
                <mat-option value="Birthday">Birthday</mat-option>
                <mat-option value="Work Anniversary">Work Anniversary</mat-option>
                <mat-option value="Festival">Festival</mat-option>
              </mat-select>
              <mat-error *ngIf="recordForm.get('event')?.invalid && recordForm.get('event')?.touched">
                Event type is required
              </mat-error>
            </mat-form-field>

            <mat-form-field appearance="outline" class="w-full">
              <mat-label>Image/Banner Link</mat-label>
              <input matInput formControlName="banner_url" placeholder="SharePoint URL or image link" />
            </mat-form-field>

            <div class="mt-4 flex justify-end gap-3">
              <button mat-button type="button" (click)="recordForm.reset()">
                Clear
              </button>
              <button mat-flat-button color="primary" type="submit" [disabled]="recordForm.invalid">
                Save Record
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AddRecordComponent {
  private fb = inject(FormBuilder);
  private http = inject(HttpClient);

  recordForm = this.fb.nonNullable.group({
    name: ['', Validators.required],
    date: ['', Validators.required],
    event: ['', Validators.required],
    banner_url: [''],
  });

  onSubmit(): void {
    if (this.recordForm.invalid) {
      this.recordForm.markAllAsTouched();
      return;
    }

    const val = this.recordForm.getRawValue();
    // Convert date to dd/mm/yyyy
    let formattedDate = '';
    if (val.date) {
      const d = new Date(val.date);
      const yyyy = d.getFullYear();
      const mm = d.getMonth() + 1; // Unpadded month as seen in user's example
      const dd = d.getDate(); // Unpadded date
      formattedDate = `${dd}/${mm}/${yyyy}`;
    }

    const payload = {
      ...val,
      date: formattedDate
    };

    console.log('SUBMIT RECORD:', payload);
    const baseUrl = environment.apiBaseUrl.replace(/\/$/, '');
    
    this.http.post(`${baseUrl}/records`, payload).subscribe({
      next: () => {
        alert('Record saved successfully!');
        this.recordForm.reset();
      },
      error: (err) => {
        console.error('Error saving record:', err);
        alert('Failed to save record. Check console for details.');
      }
    });
  }
}
