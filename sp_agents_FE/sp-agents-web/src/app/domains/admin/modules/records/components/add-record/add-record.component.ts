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

            <div class="flex flex-col gap-1 w-full mb-2">
              <label class="text-sm font-medium text-neutral-700 dark:text-neutral-300">Image/Banner</label>
              <input type="file" accept="image/*" (change)="onFileSelected($event)" class="w-full text-sm text-neutral-500 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-primary/10 file:text-primary hover:file:bg-primary/20" />
            </div>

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
    event: ['', Validators.required]
  });

  selectedFile: File | null = null;

  onFileSelected(event: any): void {
    const file = event.target.files[0];
    if (file) {
      this.selectedFile = file;
    }
  }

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

    const formData = new FormData();
    formData.append('name', val.name);
    formData.append('date', formattedDate);
    formData.append('event', val.event);
    if (this.selectedFile) {
      formData.append('banner', this.selectedFile);
    }

    console.log('SUBMIT RECORD');
    const baseUrl = environment.apiBaseUrl.replace(/\/$/, '');
    
    this.http.post(`${baseUrl}/records`, formData).subscribe({
      next: () => {
        alert('Record saved successfully!');
        this.recordForm.reset();
        this.selectedFile = null;
      },
      error: (err) => {
        console.error('Error saving record:', err);
        alert('Failed to save record. Check console for details.');
      }
    });
  }
}
