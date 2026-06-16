import { Component, ChangeDetectionStrategy } from '@angular/core';
import { Navigation } from '@/app/domains/admin/layout/ui/navigation';
import { User } from '@/app/domains/admin/layout/ui/user';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'admin-sidebar',
  imports: [Navigation, User],
  host: {
    class: 'flex w-full flex-auto flex-col',
  },
  template: `
    <!-- Header -->
    <div class="relative flex items-center gap-x-2.5 pt-5 pr-4 pb-0 pl-6">
      <!-- Logo -->
      <img
        src="/images/logo/logo.svg"
        class="size-8"
        alt="SP Agents logo"
      />

      <div
        class="text-on-surface text-lg leading-none font-bold tracking-wider"
      >
        SP Agents
      </div>

      <!-- Spacer -->
      <div class="flex-auto"></div>

      <!-- <notifications /> -->
    </div>

    <!-- Navigation -->
    <navigation class="my-4 flex-auto" />

    <!-- Spacer -->
    <div class="flex-auto"></div>


    <!-- Footer -->
    <div class="flex flex-col gap-2 border-t border-neutral-200 p-3 dark:border-neutral-700/80">
      <user />
    </div>
  `,
})
export class AdminSidebar {}
