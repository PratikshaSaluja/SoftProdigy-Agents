import { Component, ChangeDetectionStrategy } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'web-layout',
  imports: [RouterOutlet],
  template: `<router-outlet />`,
})
export class WebLayout {}
