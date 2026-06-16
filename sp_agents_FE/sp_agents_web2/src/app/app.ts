import { Component, ChangeDetectionStrategy } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-root',
  imports: [RouterOutlet],
  host: {
    // min-h-0 is required so nested flex layouts can shrink; min-h-full fills the viewport stack.
    class: 'flex min-h-0 min-h-full w-full flex-auto flex-col',
  },
  template: `<router-outlet />`,
})
export class App {}
