import { isPlatformBrowser } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  inject,
  PLATFORM_ID,
  signal,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCard } from '@angular/material/card';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { RouterLink } from '@angular/router';
import { AuthService } from '@/app/core/auth';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'auth-sign-out',
  imports: [MatButtonModule, MatCard, MatProgressSpinnerModule, RouterLink],
  template: `
    <div class="flex flex-auto items-center justify-center p-4 sm:p-12">
      <mat-card class="flex w-full max-w-sm flex-col items-center gap-6 p-8 sm:p-12">
        @if (phase() === 'signing-out') {
          <mat-progress-spinner
            mode="indeterminate"
            [diameter]="40"
            aria-hidden="true"
          />
          <p
            class="m-0 text-center text-on-surface-variant text-sm"
            id="sign-out-status"
          >
            Signing you out…
          </p>
        } @else {
          <div class="text-center" role="status" aria-live="polite">
            <h1 class="m-0 text-2xl font-extrabold tracking-tight">Signed out</h1>
            <p class="mt-2 text-on-surface-variant text-sm">
              You have been signed out of SP Agents.
            </p>
          </div>
          <a
            mat-stroked-button
            class="w-full"
            routerLink="/auth/sign-in"
          >
            Sign in
          </a>
        }
      </mat-card>
    </div>
  `,
})
export default class AuthSignOut {
  private auth = inject(AuthService);
  private platformId = inject(PLATFORM_ID);

  protected readonly phase = signal<'signing-out' | 'done'>('signing-out');

  constructor() {
    if (!isPlatformBrowser(this.platformId)) {
      return;
    }
    void this.run();
  }

  private async run(): Promise<void> {
    try {
      await this.auth.logout();
    } catch (err) {
      console.error('Sign out failed', err);
    } finally {
      this.phase.set('done');
    }
  }
}
