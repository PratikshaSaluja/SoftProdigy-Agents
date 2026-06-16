import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { UiSkeletonBlock } from '@/app/shared/ui/ui-skeleton-block';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'conversation-list-skeleton',
  imports: [UiSkeletonBlock],
  template: `
    <div
      class="flex flex-col gap-1"
      role="status"
      aria-busy="true"
      [attr.aria-label]="ariaLabel()"
    >
      <span class="sr-only">{{ ariaLabel() }}</span>
      @for (row of rows(); track row) {
        <div
          class="flex items-center justify-between rounded-lg px-4 py-3"
        >
          <div class="flex min-w-0 flex-1 flex-col gap-2">
            <ui-skeleton-block className="h-4 w-[55%] max-w-xs" />
            <ui-skeleton-block className="h-3 w-32" />
          </div>
          <ui-skeleton-block className="h-9 w-9 shrink-0 rounded-full" />
        </div>
      }
    </div>
  `,
})
export class ConversationListSkeleton {
  readonly rowCount = input(6);
  readonly ariaLabel = input('Loading conversations');

  protected readonly rows = () =>
    Array.from({ length: this.rowCount() }, (_, i) => i);
}
