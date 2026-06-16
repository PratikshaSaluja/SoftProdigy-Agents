import {
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import {
  MatSidenav,
  MatSidenavContainer,
  MatSidenavContent,
} from '@angular/material/sidenav';
import {
  ActivatedRouteSnapshot,
  NavigationCancel,
  NavigationEnd,
  NavigationError,
  NavigationStart,
  Router,
  RouterLink,
  RouterOutlet,
} from '@angular/router';
import { filter, map, merge, of } from 'rxjs';
import { Media } from '@/app/core/media';
import { Notifications } from '@/app/domains/admin/layout/ui/notifications';
import { AdminSidebar } from '@/app/domains/admin/layout/ui/sidebar';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'admin-layout',
  host: {
    // Viewport-bound shell so the app bar does not scroll away with long pages.
    class:
      'flex h-[100dvh] max-h-[100dvh] min-h-0 w-full min-w-0 flex-col overflow-hidden',
  },
  imports: [
    MatIconModule,
    MatButtonModule,
    MatProgressBarModule,
    RouterLink,
    RouterOutlet,
    MatSidenavContainer,
    MatSidenav,
    MatSidenavContent,
    AdminSidebar,
    Notifications,
  ],
  template: `
    <mat-sidenav-container class="flex h-full min-h-0 w-full flex-1 overflow-hidden">
      <mat-sidenav
        class="w-64"
        [mode]="isMobile() ? 'over' : 'side'"
        [opened]="sidenavOpened()"
        (openedChange)="sidenavOpened.set($event)"
        [disableClose]="false"
        fixedInViewport
        #sidenav="matSidenav"
      >
        <admin-sidebar />
      </mat-sidenav>

      <mat-sidenav-content
        class="flex min-h-0 w-full flex-1 flex-col !overflow-hidden lg:my-2 lg:mr-2 lg:rounded-xl lg:border lg:shadow-xs"
      >
        <div class="sticky top-0 z-30 flex shrink-0 flex-col bg-white dark:bg-neutral-950">
          @if (navLoading()) {
            <mat-progress-bar
              mode="indeterminate"
              class="h-1 shrink-0"
              aria-label="Page loading"
            />
          }
          <!-- Header: sidebar toggle (+ quick actions on small screens) -->
          <div
            class="flex items-center border-b border-neutral-200 px-4 py-3 dark:border-neutral-800 lg:border-neutral-200/80 lg:py-2.5 dark:lg:border-neutral-700/50"
          >
            <button
              type="button"
              matIconButton
              aria-label="Toggle sidebar"
              (click)="sidenav.toggle()"
            >
              <mat-icon svgIcon="menu" />
            </button>

            <div class="min-w-0 flex-1 px-2">
              @if (shellContext().pageTitle; as title) {
                <h1
                  class="truncate text-base font-semibold tracking-tight text-neutral-900 dark:text-neutral-100 sm:text-lg"
                >
                  {{ title }}
                </h1>
              }
            </div>

            <div class="flex shrink-0 items-center gap-x-2">
              @if (shellContext().showNewChat) {
                <a
                  mat-flat-button
                  routerLink="/admin/chats/new"
                  class="!hidden sm:!inline-flex"
                >
                  <mat-icon svgIcon="plus" />
                  New chat
                </a>
                <a
                  mat-icon-button
                  routerLink="/admin/chats/new"
                  class="sm:!hidden"
                  aria-label="New chat"
                >
                  <mat-icon svgIcon="plus" />
                </a>
              }
              @if (isMobile()) {
                <notifications />
              }
            </div>
          </div>
        </div>

        <!-- Routed feature: only this region scrolls; header stays in the column above -->
        <div
          class="flex min-h-0 min-w-0 flex-1 flex-col overflow-x-hidden overflow-y-hidden"
        >
          <router-outlet />
        </div>
      </mat-sidenav-content>
    </mat-sidenav-container>
  `,
})
export class AdminLayout {
  // Dependencies
  private media = inject(Media);
  private router = inject(Router);

  // State
  protected readonly isMobile = computed(() =>
    this.media.match(`(max-width: 1023px)`)()
  );

  /** Indeterminate bar while a route navigation is in progress. */
  protected readonly navLoading = signal(false);

  /** Starts open on desktop, closed on narrow viewports after first paint. */
  protected readonly sidenavOpened = signal(true);

  /** Deepest route `data.pageTitle` + `data.showNewChat` (chats module). */
  protected readonly shellContext = toSignal(
    merge(
      of(this.leafShellContext()),
      this.router.events.pipe(
        filter((e): e is NavigationEnd => e instanceof NavigationEnd),
        map(() => this.leafShellContext()),
      ),
    ),
    {
      initialValue: { pageTitle: null as string | null, showNewChat: false },
    },
  );

  constructor() {
    afterNextRender(() => {
      this.sidenavOpened.set(!this.isMobile());
    });

    this.router.events
      .pipe(
        takeUntilDestroyed(),
        filter(
          (
            e,
          ): e is
            | NavigationStart
            | NavigationEnd
            | NavigationCancel
            | NavigationError =>
            e instanceof NavigationStart ||
            e instanceof NavigationEnd ||
            e instanceof NavigationCancel ||
            e instanceof NavigationError,
        ),
      )
      .subscribe((e) => {
        if (e instanceof NavigationStart) {
          this.navLoading.set(true);
        } else {
          this.navLoading.set(false);
        }
      });
  }

  private leafShellContext(): {
    pageTitle: string | null;
    showNewChat: boolean;
  } {
    let r: ActivatedRouteSnapshot | null = this.router.routerState.snapshot.root;
    while (r?.firstChild) {
      r = r.firstChild;
    }
    const d = (r?.data ?? {}) as Record<string, unknown>;
    const raw = d['pageTitle'];
    const pageTitle =
      typeof raw === 'string' && raw.trim().length > 0 ? raw.trim() : null;
    const showNewChat = d['showNewChat'] === true;
    return { pageTitle, showNewChat };
  }
}
