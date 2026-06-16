import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCard } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { AuthService } from '@/app/core/auth';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'auth-sign-in',
  templateUrl: './sign-in.html',
  imports: [MatCard, MatButtonModule, MatIconModule, MatProgressSpinnerModule],
})
export default class AuthSignIn {
  private auth = inject(AuthService);

  protected readonly isLoading = signal(false);
  protected readonly error = signal<string | null>(null);

  async signIn(): Promise<void> {
    this.isLoading.set(true);
    this.error.set(null);
    try {
      await this.auth.login();
    } catch {
      this.error.set('Sign in failed. Please try again.');
      this.isLoading.set(false);
    }
  }
}
