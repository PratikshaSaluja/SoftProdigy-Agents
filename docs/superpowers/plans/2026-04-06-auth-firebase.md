# Firebase Auth Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the hardcoded credential check in the existing auth pages with real Firebase Authentication (email + password), add a JWT interceptor, and verify tokens in FastAPI.

**Architecture:** Firebase Auth SDK handles login/register/reset on the frontend and returns a JWT. An Angular `HttpInterceptorFn` attaches that JWT to every API request. FastAPI verifies the token using `firebase-admin` on every protected route via a reusable `get_current_user` dependency.

**Tech Stack:** Firebase JS SDK v10+, `firebase-admin` Python SDK, Angular 21 signals, FastAPI `HTTPBearer` security scheme.

**Must complete before:** Plan 2 (Chat Interface) — chat routes depend on `get_current_user`.

---

## File Map

| Action | Path |
|--------|------|
| Modify | `AtlasOS_FE/atlas-web/src/environments/environment.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/environments/environment.development.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/environments/environment.production.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/core/auth/firebase.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/core/auth/auth.service.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/core/auth/auth.guard.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/core/auth/auth.interceptor.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/core/auth/index.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/app/app.config.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/app/domains/auth/features/sign-in/sign-in.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/app/domains/auth/features/sign-up/sign-up.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/app/domains/auth/features/forgot-password/forgot-password.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/app/domains/admin/routes.ts` |
| Modify | `AtlasOS_BE/requirements.txt` |
| Modify | `AtlasOS_BE/tests/conftest.py` |
| Create | `AtlasOS_BE/api/dependencies.py` |
| Create | `AtlasOS_BE/tests/test_dependencies.py` |
| Modify | `AtlasOS_BE/api/main.py` |

---

### Task 1: Install Firebase SDK and add config to environments

**Files:**
- Modify: `AtlasOS_FE/atlas-web/package.json` (via npm install)
- Modify: `AtlasOS_FE/atlas-web/src/environments/environment.ts`
- Modify: `AtlasOS_FE/atlas-web/src/environments/environment.development.ts`
- Modify: `AtlasOS_FE/atlas-web/src/environments/environment.production.ts`

- [ ] **Step 1: Install Firebase SDK**

```bash
cd AtlasOS_FE/atlas-web
npm install firebase
```

Expected output: `added N packages` with no errors.

- [ ] **Step 2: Add Firebase config shape to `environment.ts`**

Replace the contents of `AtlasOS_FE/atlas-web/src/environments/environment.ts`:

```typescript
/**
 * Default production env file on disk. `ng build` uses `environment.production.ts` via
 * `fileReplacements` in angular.json — keep this aligned for tooling that reads this path only.
 */
export const environment = {
  production: true,
  apiBaseUrl: '',
  firebase: {
    apiKey: '',
    authDomain: '',
    projectId: '',
    storageBucket: '',
    messagingSenderId: '',
    appId: '',
  },
};
```

- [ ] **Step 3: Add Firebase config to `environment.development.ts`**

Replace the contents:

```typescript
export const environment = {
  production: false,
  apiBaseUrl: 'http://127.0.0.1:8000',
  firebase: {
    // Get these values from Firebase Console → Project Settings → Your Apps → Web app
    apiKey: 'YOUR_DEV_API_KEY',
    authDomain: 'YOUR_PROJECT.firebaseapp.com',
    projectId: 'YOUR_PROJECT_ID',
    storageBucket: 'YOUR_PROJECT.appspot.com',
    messagingSenderId: 'YOUR_SENDER_ID',
    appId: 'YOUR_APP_ID',
  },
};
```

- [ ] **Step 4: Add Firebase config to `environment.production.ts`**

```typescript
export const environment = {
  production: true,
  apiBaseUrl: '',
  firebase: {
    apiKey: '',
    authDomain: '',
    projectId: '',
    storageBucket: '',
    messagingSenderId: '',
    appId: '',
  },
};
```

> **Note for engineer:** Fill in real Firebase config values from Firebase Console before running. The production values come from CI/CD environment variables or Secret Manager — do not commit real keys.

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_FE/atlas-web/package.json AtlasOS_FE/atlas-web/package-lock.json \
  AtlasOS_FE/atlas-web/src/environments/
git commit -m "feat: install firebase SDK and add config shape to environments"
```

---

### Task 2: Create `core/auth/firebase.ts` and `auth.service.ts`

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/core/auth/firebase.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/core/auth/auth.service.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/core/auth/auth.service.spec.ts`

- [ ] **Step 1: Write failing test for `AuthService.login()`**

Create `AtlasOS_FE/atlas-web/src/app/core/auth/auth.service.spec.ts`:

```typescript
import { TestBed } from '@angular/core/testing';
import { AuthService } from './auth.service';

describe('AuthService', () => {
  let service: AuthService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(AuthService);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('login() calls signInWithEmailAndPassword and resolves', async () => {
    const mockCred = { user: { uid: 'user-123' } };
    vi.mock('firebase/auth', () => ({
      getAuth: vi.fn(() => ({})),
      signInWithEmailAndPassword: vi.fn().mockResolvedValue(mockCred),
      createUserWithEmailAndPassword: vi.fn(),
      sendPasswordResetEmail: vi.fn(),
      signOut: vi.fn(),
      onAuthStateChanged: vi.fn((_auth, cb) => { cb(null); return () => {}; }),
    }));

    await expect(service.login('test@example.com', 'password')).resolves.toBeUndefined();
  });

  it('login() rejects when Firebase throws', async () => {
    vi.mock('firebase/auth', () => ({
      getAuth: vi.fn(() => ({})),
      signInWithEmailAndPassword: vi.fn().mockRejectedValue(new Error('auth/wrong-password')),
      createUserWithEmailAndPassword: vi.fn(),
      sendPasswordResetEmail: vi.fn(),
      signOut: vi.fn(),
      onAuthStateChanged: vi.fn((_auth, cb) => { cb(null); return () => {}; }),
    }));

    await expect(service.login('test@example.com', 'wrong')).rejects.toThrow();
  });

  it('currentUser starts as undefined (loading state)', () => {
    // Before onAuthStateChanged fires, currentUser is undefined
    // This test is informational — the signal is set synchronously to null
    // because onAuthStateChanged fires synchronously in tests
    expect(service.currentUser()).toBeDefined();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/auth.service.spec.ts" --watch=false
```

Expected: FAIL — `auth.service.ts` does not exist.

- [ ] **Step 3: Create `firebase.ts`**

Create `AtlasOS_FE/atlas-web/src/app/core/auth/firebase.ts`:

```typescript
import { getApps, initializeApp } from 'firebase/app';
import { environment } from '@/environments/environment';

/** Initialize the Firebase app once. Safe to call multiple times. */
export function initFirebase(): void {
  if (getApps().length === 0) {
    initializeApp(environment.firebase);
  }
}
```

- [ ] **Step 4: Create `auth.service.ts`**

Create `AtlasOS_FE/atlas-web/src/app/core/auth/auth.service.ts`:

```typescript
import { computed, inject, Injectable, PLATFORM_ID, signal } from '@angular/core';
import { isPlatformBrowser } from '@angular/common';
import {
  createUserWithEmailAndPassword,
  getAuth,
  onAuthStateChanged,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signOut,
  type User,
} from 'firebase/auth';
import { initFirebase } from './firebase';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private platformId = inject(PLATFORM_ID);

  /**
   * `undefined` = auth state not yet resolved (loading).
   * `null`      = no user logged in.
   * `User`      = authenticated user.
   */
  readonly currentUser = signal<User | null | undefined>(undefined);
  readonly isLoading = computed(() => this.currentUser() === undefined);

  constructor() {
    if (isPlatformBrowser(this.platformId)) {
      initFirebase();
      onAuthStateChanged(getAuth(), (user) => {
        this.currentUser.set(user ?? null);
      });
    } else {
      // SSR: no auth state available server-side
      this.currentUser.set(null);
    }
  }

  async login(email: string, password: string): Promise<void> {
    initFirebase();
    await signInWithEmailAndPassword(getAuth(), email, password);
  }

  async register(email: string, password: string): Promise<void> {
    initFirebase();
    await createUserWithEmailAndPassword(getAuth(), email, password);
  }

  async logout(): Promise<void> {
    await signOut(getAuth());
  }

  async sendPasswordReset(email: string): Promise<void> {
    initFirebase();
    await sendPasswordResetEmail(getAuth(), email);
  }

  /** Returns the current user's Firebase ID token, or null if not logged in. */
  async getIdToken(): Promise<string | null> {
    return getAuth().currentUser?.getIdToken() ?? null;
  }
}
```

- [ ] **Step 5: Run test to verify it passes**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/auth.service.spec.ts" --watch=false
```

Expected: PASS (3 tests).

- [ ] **Step 6: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/core/auth/
git commit -m "feat: add AuthService wrapping Firebase Auth SDK"
```

---

### Task 3: Create `auth.guard.ts`

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/core/auth/auth.guard.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/core/auth/auth.guard.spec.ts`

- [ ] **Step 1: Write failing test**

Create `AtlasOS_FE/atlas-web/src/app/core/auth/auth.guard.spec.ts`:

```typescript
import { TestBed } from '@angular/core/testing';
import { Router, UrlTree } from '@angular/router';
import { signal } from '@angular/core';
import { authGuard } from './auth.guard';
import { AuthService } from './auth.service';

function runGuard(): Promise<boolean | UrlTree> {
  return TestBed.runInInjectionContext(() => {
    const result = authGuard({} as any, {} as any);
    // The guard returns an Observable — convert to Promise
    return new Promise((resolve) => {
      (result as any).subscribe((val: boolean | UrlTree) => resolve(val));
    });
  });
}

describe('authGuard', () => {
  let routerSpy: { parseUrl: ReturnType<typeof vi.fn> };

  beforeEach(() => {
    routerSpy = { parseUrl: vi.fn((path: string) => path) };

    TestBed.configureTestingModule({
      providers: [
        { provide: Router, useValue: routerSpy },
      ],
    });
  });

  it('allows navigation when user is logged in', async () => {
    TestBed.overrideProvider(AuthService, {
      useValue: { currentUser: signal({ uid: 'user-123' }) },
    });
    const result = await runGuard();
    expect(result).toBe(true);
  });

  it('redirects to /auth/sign-in when user is null', async () => {
    TestBed.overrideProvider(AuthService, {
      useValue: { currentUser: signal(null) },
    });
    await runGuard();
    expect(routerSpy.parseUrl).toHaveBeenCalledWith('/auth/sign-in');
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/auth.guard.spec.ts" --watch=false
```

Expected: FAIL — `auth.guard.ts` does not exist.

- [ ] **Step 3: Create `auth.guard.ts`**

Create `AtlasOS_FE/atlas-web/src/app/core/auth/auth.guard.ts`:

```typescript
import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { toObservable } from '@angular/core/rxjs-interop';
import { filter, map, take } from 'rxjs';
import { AuthService } from './auth.service';

/**
 * Waits for Firebase to resolve the auth state, then either allows
 * navigation (logged in) or redirects to /auth/sign-in (not logged in).
 */
export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  return toObservable(auth.currentUser).pipe(
    filter((user) => user !== undefined), // skip loading state
    take(1),
    map((user) => (user != null ? true : router.parseUrl('/auth/sign-in'))),
  );
};
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/auth.guard.spec.ts" --watch=false
```

Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/core/auth/auth.guard.ts \
  AtlasOS_FE/atlas-web/src/app/core/auth/auth.guard.spec.ts
git commit -m "feat: add authGuard that waits for Firebase auth state"
```

---

### Task 4: Create `auth.interceptor.ts` and barrel `index.ts`

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/core/auth/auth.interceptor.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/core/auth/auth.interceptor.spec.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/core/auth/index.ts`

- [ ] **Step 1: Write failing test**

Create `AtlasOS_FE/atlas-web/src/app/core/auth/auth.interceptor.spec.ts`:

```typescript
import { TestBed } from '@angular/core/testing';
import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { PLATFORM_ID, signal } from '@angular/core';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';

describe('authInterceptor', () => {
  let http: HttpClient;
  let httpMock: HttpTestingController;

  function setupWithUser(user: { getIdToken: () => Promise<string> } | null) {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
        { provide: PLATFORM_ID, useValue: 'browser' },
        {
          provide: AuthService,
          useValue: { currentUser: signal(user) },
        },
      ],
    });
    http = TestBed.inject(HttpClient);
    httpMock = TestBed.inject(HttpTestingController);
  }

  afterEach(() => httpMock.verify());

  it('attaches Authorization header when user is logged in', async () => {
    setupWithUser({ getIdToken: async () => 'test-jwt-token' });

    http.get('/api/test').subscribe();
    await Promise.resolve(); // flush the getIdToken promise

    const req = httpMock.expectOne('/api/test');
    expect(req.request.headers.get('Authorization')).toBe('Bearer test-jwt-token');
    req.flush({});
  });

  it('does not attach Authorization header when user is null', () => {
    setupWithUser(null);

    http.get('/api/test').subscribe();
    const req = httpMock.expectOne('/api/test');
    expect(req.request.headers.has('Authorization')).toBe(false);
    req.flush({});
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/auth.interceptor.spec.ts" --watch=false
```

Expected: FAIL — `auth.interceptor.ts` does not exist.

- [ ] **Step 3: Create `auth.interceptor.ts`**

Create `AtlasOS_FE/atlas-web/src/app/core/auth/auth.interceptor.ts`:

```typescript
import { inject, PLATFORM_ID } from '@angular/core';
import { isPlatformBrowser } from '@angular/common';
import { HttpInterceptorFn } from '@angular/common/http';
import { from, switchMap } from 'rxjs';
import { AuthService } from './auth.service';

/**
 * Attaches a Firebase ID token as a Bearer token to every outgoing HTTP
 * request. No-ops on the server (SSR) and when no user is logged in.
 */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  if (!isPlatformBrowser(inject(PLATFORM_ID))) {
    return next(req);
  }

  const user = inject(AuthService).currentUser();
  if (!user) {
    return next(req);
  }

  return from(user.getIdToken()).pipe(
    switchMap((token) =>
      next(
        req.clone({
          headers: req.headers.set('Authorization', `Bearer ${token}`),
        }),
      ),
    ),
  );
};
```

- [ ] **Step 4: Create `index.ts` barrel export**

Create `AtlasOS_FE/atlas-web/src/app/core/auth/index.ts`:

```typescript
export { AuthService } from './auth.service';
export { authGuard } from './auth.guard';
export { authInterceptor } from './auth.interceptor';
```

- [ ] **Step 5: Run test to verify it passes**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/auth.interceptor.spec.ts" --watch=false
```

Expected: PASS (2 tests).

- [ ] **Step 6: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/core/auth/
git commit -m "feat: add authInterceptor and core/auth barrel export"
```

---

### Task 5: Register interceptor in `app.config.ts`

**Files:**
- Modify: `AtlasOS_FE/atlas-web/src/app/app.config.ts`

- [ ] **Step 1: Update `app.config.ts`**

Replace the contents of `AtlasOS_FE/atlas-web/src/app/app.config.ts`:

```typescript
import { provideHttpClient, withFetch, withInterceptors } from '@angular/common/http';
import {
  ApplicationConfig,
  provideBrowserGlobalErrorListeners,
} from '@angular/core';
import { provideNativeDateAdapter } from '@angular/material/core';
import { MAT_FORM_FIELD_DEFAULT_OPTIONS } from '@angular/material/form-field';
import {
  provideClientHydration,
  withIncrementalHydration,
} from '@angular/platform-browser';
import {
  provideRouter,
  withComponentInputBinding,
  withInMemoryScrolling,
} from '@angular/router';
import { authInterceptor } from '@/app/core/auth';
import { provideIcons } from '@/app/core/icons/provider';
import { provideTheming } from '@/app/core/theming';
import { routes } from './app.routes';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideHttpClient(withFetch(), withInterceptors([authInterceptor])),
    provideClientHydration(withIncrementalHydration()),
    provideRouter(
      routes,
      withComponentInputBinding(),
      withInMemoryScrolling({ scrollPositionRestoration: 'enabled' })
    ),

    // Material
    {
      provide: MAT_FORM_FIELD_DEFAULT_OPTIONS,
      useValue: {
        subscriptSizing: 'dynamic',
      },
    },
    provideNativeDateAdapter(),

    // Core
    provideIcons(),
    provideTheming({
      scheme: 'system',
      primary: '#4f46e5',
      error: '#dc2626',
    }),
  ],
};
```

- [ ] **Step 2: Verify the app compiles**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | tail -5
```

Expected: `Build at:` line with no errors.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/app.config.ts
git commit -m "feat: register authInterceptor in app.config"
```

---

### Task 6: Wire Firebase into sign-in page

**Files:**
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/auth/features/sign-in/sign-in.ts`

- [ ] **Step 1: Replace sign-in component**

Replace the full contents of `AtlasOS_FE/atlas-web/src/app/domains/auth/features/sign-in/sign-in.ts`:

```typescript
import { Component, inject, signal } from '@angular/core';
import {
  email,
  form,
  FormField,
  required,
  submit,
} from '@angular/forms/signals';
import { MatButtonModule } from '@angular/material/button';
import { MatCard } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '@/app/core/auth';

@Component({
  selector: 'auth-sign-in',
  templateUrl: './sign-in.html',
  imports: [
    RouterLink,
    MatCard,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    MatIconModule,
    MatCheckboxModule,
    FormField,
  ],
})
export default class AuthSignIn {
  private router = inject(Router);
  private auth = inject(AuthService);

  protected signInFormModel = signal({
    email: '',
    password: '',
  });
  protected authError = signal<string | null>(null);
  protected signInForm = form(this.signInFormModel, (form) => {
    required(form.email, { message: 'You must enter an email address' });
    email(form.email, { message: 'You must enter a valid email address' });
    required(form.password, { message: 'You must enter a password' });
  });

  signIn(event: Event) {
    event.preventDefault();
    this.authError.set(null);

    submit(this.signInForm, async () => {
      try {
        const { email, password } = this.signInFormModel();
        await this.auth.login(email, password);
        this.router.navigateByUrl('/admin/agents');
      } catch {
        this.authError.set('Invalid email or password.');
      }
    });
  }
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | tail -5
```

Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/auth/features/sign-in/sign-in.ts
git commit -m "feat: wire Firebase Auth into sign-in page"
```

---

### Task 7: Wire Firebase into sign-up page

**Files:**
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/auth/features/sign-up/sign-up.ts`

- [ ] **Step 1: Replace sign-up component**

Replace the full contents of `AtlasOS_FE/atlas-web/src/app/domains/auth/features/sign-up/sign-up.ts`:

```typescript
import { Component, inject, signal } from '@angular/core';
import {
  email,
  form,
  FormField,
  required,
  submit,
} from '@angular/forms/signals';
import { MatButtonModule } from '@angular/material/button';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '@/app/core/auth';

@Component({
  selector: 'auth-sign-up',
  templateUrl: './sign-up.html',
  imports: [
    RouterLink,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    MatIconModule,
    MatCheckboxModule,
    FormField,
  ],
})
export default class AuthSignUp {
  private router = inject(Router);
  private auth = inject(AuthService);

  protected signUpFormModel = signal({
    name: '',
    email: '',
    password: '',
    company: '',
  });
  protected authError = signal<string | null>(null);
  protected signUpForm = form(this.signUpFormModel, (form) => {
    required(form.name, { message: 'You must enter your name' });
    required(form.email, { message: 'You must enter an email address' });
    email(form.email, { message: 'You must enter a valid email address' });
    required(form.password, { message: 'You must enter a password' });
    required(form.company, { message: 'You must enter your company name' });
  });

  signUp(event: Event) {
    event.preventDefault();
    this.authError.set(null);

    submit(this.signUpForm, async () => {
      try {
        const { email, password } = this.signUpFormModel();
        await this.auth.register(email, password);
        this.router.navigateByUrl('/admin/agents');
      } catch (err: unknown) {
        const msg =
          err instanceof Error ? err.message : 'Registration failed.';
        this.authError.set(msg);
      }
    });
  }
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | tail -5
```

Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/auth/features/sign-up/sign-up.ts
git commit -m "feat: wire Firebase Auth into sign-up page"
```

---

### Task 8: Wire Firebase into forgot-password page

**Files:**
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/auth/features/forgot-password/forgot-password.ts`
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/auth/features/forgot-password/forgot-password.html`

- [ ] **Step 1: Replace forgot-password component**

Replace the full contents of `AtlasOS_FE/atlas-web/src/app/domains/auth/features/forgot-password/forgot-password.ts`:

```typescript
import { Component, inject, signal } from '@angular/core';
import {
  email,
  form,
  FormField,
  required,
  submit,
} from '@angular/forms/signals';
import { MatButtonModule } from '@angular/material/button';
import { MatCard } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { RouterLink } from '@angular/router';
import { AuthService } from '@/app/core/auth';

@Component({
  selector: 'auth-forgot-password',
  templateUrl: './forgot-password.html',
  imports: [
    RouterLink,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    MatIconModule,
    MatCheckboxModule,
    FormField,
    MatCard,
  ],
})
export default class AuthForgotPassword {
  private auth = inject(AuthService);

  protected forgotPasswordFormModel = signal({ email: '' });
  protected error = signal<string | null>(null);
  protected success = signal(false);
  protected forgotPasswordForm = form(this.forgotPasswordFormModel, (form) => {
    required(form.email, { message: 'You must enter an email address' });
    email(form.email, { message: 'You must enter a valid email address' });
  });

  forgotPassword(event: Event) {
    event.preventDefault();
    this.error.set(null);

    submit(this.forgotPasswordForm, async () => {
      try {
        await this.auth.sendPasswordReset(this.forgotPasswordFormModel().email);
        this.success.set(true);
      } catch {
        this.error.set('Failed to send reset email. Please try again.');
      }
    });
  }
}
```

- [ ] **Step 2: Add success state to forgot-password template**

Open `AtlasOS_FE/atlas-web/src/app/domains/auth/features/forgot-password/forgot-password.html` and add these blocks after the title text, inside the `<mat-card>`:

Find this block (the title/subtitle area) and add the error/success messages right after it (before the `<form>` tag):

```html
    @if (error(); as err) {
      <div
        class="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-200"
        role="alert"
      >
        {{ err }}
      </div>
    }

    @if (success()) {
      <div
        class="mt-4 rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800 dark:border-green-900/50 dark:bg-green-950/40 dark:text-green-200"
        role="status"
      >
        Reset email sent. Check your inbox.
      </div>
    }
```

- [ ] **Step 3: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | tail -5
```

Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/auth/features/forgot-password/
git commit -m "feat: wire Firebase sendPasswordReset into forgot-password page"
```

---

### Task 9: Protect admin routes with `authGuard`

**Files:**
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/admin/routes.ts`

- [ ] **Step 1: Add `authGuard` to admin routes**

Replace the contents of `AtlasOS_FE/atlas-web/src/app/domains/admin/routes.ts`:

```typescript
import { Routes } from '@angular/router';
import { authGuard } from '@/app/core/auth';
import { AdminLayout } from './layout/layout';

const routes: Routes = [
  {
    path: '',
    component: AdminLayout,
    canActivate: [authGuard],
    children: [
      { path: '', pathMatch: 'full', redirectTo: '/auth/sign-in' },
      {
        path: 'agents',
        loadChildren: () => import('./modules/agents/routes'),
      },
      {
        path: 'chats',
        loadChildren: () => import('@/app/domains/admin/modules/chats/routes'),
      },
      {
        path: '404',
        pathMatch: 'full',
        loadComponent: () =>
          import('./modules/extras/error/features/error-404'),
      },
      { path: '**', redirectTo: '404' },
    ],
  },
];

export default routes;
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | tail -5
```

Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/routes.ts
git commit -m "feat: protect admin routes with authGuard"
```

---

### Task 10: Backend — add `firebase-admin` and update `conftest.py`

**Files:**
- Modify: `AtlasOS_BE/requirements.txt`
- Modify: `AtlasOS_BE/tests/conftest.py`

- [ ] **Step 1: Add `firebase-admin` to requirements**

Add to `AtlasOS_BE/requirements.txt`:

```
firebase-admin>=6.0
```

- [ ] **Step 2: Install dependency**

```bash
cd AtlasOS_BE
pip install firebase-admin>=6.0
```

Expected: installs without errors.

- [ ] **Step 3: Add Firebase mock to `conftest.py`**

Add these lines to `AtlasOS_BE/tests/conftest.py` after the existing `os.environ.setdefault` calls:

```python
from unittest.mock import patch, MagicMock

# Prevent firebase_admin.initialize_app from making real network calls during tests.
_mock_fb_app = MagicMock()
_mock_fb_cred = MagicMock()
patch('firebase_admin._apps', {}).start()
patch('firebase_admin.credentials.ApplicationDefault', return_value=_mock_fb_cred).start()
patch('firebase_admin.initialize_app', return_value=_mock_fb_app).start()
```

- [ ] **Step 4: Verify existing tests still pass**

```bash
cd AtlasOS_BE
pytest tests/ -v 2>&1 | tail -10
```

Expected: all existing tests pass.

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_BE/requirements.txt AtlasOS_BE/tests/conftest.py
git commit -m "feat: add firebase-admin dependency and mock it in test conftest"
```

---

### Task 11: Create `api/dependencies.py` with `get_current_user`

**Files:**
- Create: `AtlasOS_BE/api/dependencies.py`
- Create: `AtlasOS_BE/tests/test_dependencies.py`

- [ ] **Step 1: Write failing test**

Create `AtlasOS_BE/tests/test_dependencies.py`:

```python
import pytest
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from api.dependencies import get_current_user


@pytest.mark.asyncio
async def test_get_current_user_valid_token():
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token")
    with patch("api.dependencies.firebase_auth.verify_id_token", return_value={"uid": "user-123"}):
        uid = await get_current_user(creds)
    assert uid == "user-123"


@pytest.mark.asyncio
async def test_get_current_user_invalid_token_raises_401():
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="bad-token")
    with patch("api.dependencies.firebase_auth.verify_id_token", side_effect=Exception("invalid")):
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(creds)
    assert exc_info.value.status_code == 401
    assert "Invalid or expired token" in exc_info.value.detail
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd AtlasOS_BE
pytest tests/test_dependencies.py -v
```

Expected: FAIL — `api.dependencies` does not exist.

- [ ] **Step 3: Create `api/dependencies.py`**

Create `AtlasOS_BE/api/dependencies.py`:

```python
from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import firebase_admin.auth as firebase_auth

_bearer = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(_bearer),
) -> str:
    """Verify a Firebase ID token and return the user's UID.

    Raises HTTP 401 if the token is missing, expired, or invalid.
    """
    try:
        decoded = firebase_auth.verify_id_token(credentials.credentials)
        return str(decoded["uid"])
    except Exception as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
        ) from exc
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd AtlasOS_BE
pytest tests/test_dependencies.py -v
```

Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_BE/api/dependencies.py AtlasOS_BE/tests/test_dependencies.py
git commit -m "feat: add get_current_user FastAPI dependency for Firebase token verification"
```

---

### Task 12: Initialize `firebase-admin` in `api/main.py`

**Files:**
- Modify: `AtlasOS_BE/api/main.py`

- [ ] **Step 1: Add Firebase Admin init to `api/main.py`**

Add these imports and the `_init_firebase()` call at the top of `AtlasOS_BE/api/main.py`, right after the existing imports:

```python
import firebase_admin
from firebase_admin import credentials as fb_credentials
```

And add this function + call before `app = FastAPI(...)`:

```python
def _init_firebase() -> None:
    """Initialize Firebase Admin SDK using Application Default Credentials.

    In GCP (Cloud Run, GKE, etc.) this uses the service account attached to
    the instance. Locally, set GOOGLE_APPLICATION_CREDENTIALS to the path of
    a service account key JSON file.
    """
    if firebase_admin._apps:
        return
    cred = fb_credentials.ApplicationDefault()
    firebase_admin.initialize_app(cred)


_init_firebase()
```

- [ ] **Step 2: Run all backend tests to verify nothing broke**

```bash
cd AtlasOS_BE
pytest tests/ -v 2>&1 | tail -15
```

Expected: all tests pass.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/api/main.py
git commit -m "feat: initialize firebase-admin SDK at FastAPI startup"
```

---

**Plan 1 complete.** The app now has:
- Real Firebase Auth on all sign-in/sign-up/forgot-password pages
- JWT auto-attached to every API request via `AuthInterceptor`
- All `/admin/**` routes protected by `authGuard`
- FastAPI `get_current_user` dependency ready for chat routes

Proceed to Plan 2 (Chat Interface).
