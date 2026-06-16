import { Component, ChangeDetectionStrategy } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'coming-soon-layout',
  imports: [RouterOutlet],
  template: `<router-outlet />`,
})
export default class ComingSoonLayout {}
