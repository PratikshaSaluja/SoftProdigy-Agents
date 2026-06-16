import { ChangeDetectionStrategy, Component, input } from '@angular/core';

/** Pulse block for skeleton layouts (Tailwind `animate-pulse`). */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'ui-skeleton-block',
  template: `
    <div
      class="animate-pulse rounded-md bg-neutral-200/90 dark:bg-white/10"
      [class]="className()"
      role="presentation"
      aria-hidden="true"
    ></div>
  `,
})
export class UiSkeletonBlock {
  /** Extra Tailwind utility classes, e.g. `h-4 w-3/4`. */
  readonly className = input<string>('');
}
