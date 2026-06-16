import { ChangeDetectionStrategy, Component, inject, OnInit } from '@angular/core';
import { Router } from '@angular/router';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'auth-forgot-password',
  template: '',
  imports: [],
})
export default class AuthForgotPassword implements OnInit {
  private router = inject(Router);

  ngOnInit(): void {
    void this.router.navigate(['/auth/sign-in']);
  }
}
