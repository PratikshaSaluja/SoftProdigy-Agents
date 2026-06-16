import { ChangeDetectionStrategy, Component, inject, OnInit } from '@angular/core';
import { Router } from '@angular/router';

@Component({
  selector: 'chat-history',
  template: '',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export default class ChatHistory implements OnInit {
  private router = inject(Router);
  ngOnInit(): void { this.router.navigate(['/admin/chats']); }
}
