import { Component, ChangeDetectionStrategy } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'documentation-layout',
  imports: [RouterOutlet],
  template: `<router-outlet />`,
})
export default class DocumentationLayout {}
