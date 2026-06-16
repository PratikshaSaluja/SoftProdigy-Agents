import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { UiSkeletonBlock } from '@/app/shared/ui/ui-skeleton-block';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'message-thread-skeleton',
  imports: [UiSkeletonBlock],
  template: `
    <div
      class="flex flex-col gap-6 px-4 py-4"
      role="status"
      aria-busy="true"
      [attr.aria-label]="ariaLabel()"
    >
      <span class="sr-only">{{ ariaLabel() }}</span>
      @for (row of rows(); track row; let odd = $odd) {
        <div
          class="flex gap-3"
          [class.flex-row-reverse]="odd"
        >
          <ui-skeleton-block className="h-8 w-8 shrink-0 rounded-full" />
          <div
            class="flex max-w-[80%] flex-col gap-2"
            [class.items-end]="odd"
          >
            @if (odd) {
              <ui-skeleton-block
                className="h-10 w-48 rounded-2xl rounded-tr-sm"
              />
            } @else {
              <ui-skeleton-block
                className="h-16 min-w-[12rem] w-full rounded-2xl rounded-tl-sm"
              />
            }
          </div>
        </div>
      }
    </div>
  `,
})
export class MessageThreadSkeleton {
  readonly bubbleCount = input(4);
  readonly ariaLabel = input('Loading messages');

  protected readonly rows = () =>
    Array.from({ length: this.bubbleCount() }, (_, i) => i);
}
