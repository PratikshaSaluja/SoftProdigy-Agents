import {
  ChangeDetectionStrategy,
  Component,
  computed,
  input,
  model,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'client-context-selector',
  imports: [MatButtonModule, MatIconModule, MatMenuModule],
  template: `
    <button
      mat-stroked-button
      type="button"
      [matMenuTriggerFor]="clientMenu"
      [disabled]="disabled()"
      class="max-w-[min(12rem,40vw)] gap-1"
      aria-label="Select client context for this chat"
    >
      <span class="truncate text-sm font-medium">{{ label() }}</span>
      <mat-icon class="shrink-0 text-base" svgIcon="chevron-down" />
    </button>

    <mat-menu #clientMenu="matMenu">
      <button mat-menu-item type="button" (click)="selectedClientId.set(null)">
        <span>Auto</span>
      </button>
      @for (c of clients(); track c.id) {
        <button
          mat-menu-item
          type="button"
          [class.font-semibold]="c.id === selectedClientId()"
          (click)="selectedClientId.set(c.id)"
        >
          <span class="truncate">{{ c.name }}</span>
        </button>
      }
    </mat-menu>
  `,
})
export class ClientContextSelector {
  readonly clients = input<{ id: string; name: string }[]>([]);
  readonly selectedClientId = model<string | null>(null);
  readonly disabled = input(false);

  readonly label = computed(() => {
    const id = this.selectedClientId();
    if (!id) {
      return 'Auto';
    }
    const c = this.clients().find((x) => x.id === id);
    return c?.name ?? 'Client';
  });
}
