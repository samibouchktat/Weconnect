import { HttpClient, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { Observable, catchError, defer, finalize, firstValueFrom, map, of, shareReplay, switchMap, tap, throwError } from 'rxjs';

export type Role = 'ADMIN' | 'CLIENT';
export type AccountStatus = 'ACTIVE' | 'SUSPENDED';

export interface Account {
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  role: Role;
  status: AccountStatus;
  created_at: string;
}

interface AccessResponse {
  access_token: string;
  user: Account;
}

const AUTH = '/api/v1/auth';

async function withSessionLock<T>(operation: () => Promise<T>): Promise<T> {
  return navigator.locks ? await navigator.locks.request('weconnect-session', operation) : operation();
}

@Injectable({ providedIn: 'root' })
export class Identity {
  private readonly http = inject(HttpClient);
  private readonly session = signal<AccessResponse | null>(null);
  private refreshInProgress?: Observable<Account | null>;

  readonly account = computed(() => this.session()?.user ?? null);
  readonly token = computed(() => this.session()?.access_token ?? null);

  signIn(email: string, password: string): Observable<Account> {
    return defer(() => withSessionLock(async () => {
      const session = await firstValueFrom(this.http.post<AccessResponse>(AUTH + '/login', { email, password }));
      this.session.set(session);
      return session.user;
    }));
  }

  refresh(): Observable<Account | null> {
    this.refreshInProgress ??= defer(() => withSessionLock(async () => {
      try {
        const session = await firstValueFrom(this.http.post<AccessResponse>(AUTH + '/refresh', null));
        this.session.set(session);
        return session.user;
      } catch (error) {
        if (error instanceof HttpErrorResponse && error.status === 401) {
          this.session.set(null);
          return null;
        }
        throw error;
      }
    })).pipe(
      finalize(() => { this.refreshInProgress = undefined; }),
      shareReplay({ bufferSize: 1, refCount: false }),
    );
    return this.refreshInProgress;
  }

  signOut(): Observable<void> {
    return defer(() => withSessionLock(async () => {
      await firstValueFrom(this.http.post<void>(AUTH + '/logout', null));
      this.session.set(null);
    }));
  }

  updateProfile(data: { first_name: string; last_name: string; email?: string; current_password?: string }): Observable<Account> {
    return this.http.patch<Account>(AUTH + '/me', data).pipe(
      tap(account => this.session.update(session =>
        !session || data.email ? null : { ...session, user: account }
      )),
    );
  }

  updatePassword(current_password: string, new_password: string): Observable<void> {
    return this.http.post<void>(AUTH + '/change-password', { current_password, new_password }).pipe(
      tap(() => this.session.set(null)),
    );
  }
}

function isProtected(url: string): boolean {
  return /^\/api\/v1\/(?:admin\/(?:health|devices|protocols|dashboards)(?:[/?]|$)|devices(?:[/?]|$)|commands(?:[/?]|$)|dashboards(?:[/?]|$)|ws-ticket(?:[/?]|$)|protocols(?:[/?]|$)|openapi\.json(?:[/?]|$)|users(?:[/?]|$)|device-profiles(?:[/?]|$)|auth\/(?:me|change-password)(?:[/?]|$))/.test(url);
}

export const identityInterceptor: HttpInterceptorFn = (request, next) => {
  if (!isProtected(request.url)) return next(request);
  const identity = inject(Identity);
  const router = inject(Router);
  const original = identity.token();
  const send = (token: string | null) => next(token ?
    request.clone({ setHeaders: { Authorization: 'Bearer ' + token } }) : request
  );

  return send(original).pipe(catchError((error: unknown) => {
    if (!(error instanceof HttpErrorResponse) || error.status !== 401 || !original) {
      return throwError(() => error);
    }
    const current = identity.token();
    if (current && current !== original) return send(current);
    return identity.refresh().pipe(switchMap(account => {
      if (account) return send(identity.token());
      void router.navigateByUrl('/connexion');
      return throwError(() => error);
    }));
  }));
};

export const signedIn: CanActivateFn = (_route, state) => {
  const identity = inject(Identity);
  const router = inject(Router);
  if (identity.account()) return true;
  const loginPage = () => router.createUrlTree(['/connexion'], { queryParams: { retour: state.url } });
  return identity.refresh().pipe(map(account => account ? true : loginPage()), catchError(() => of(loginPage())));
};

export const adminOnly: CanActivateFn = () => {
  const identity = inject(Identity);
  const router = inject(Router);
  if (identity.account()) return identity.account()?.role === 'ADMIN' || router.createUrlTree(['/espace']);
  return identity.refresh().pipe(
    map(account => account?.role === 'ADMIN' ? true : router.createUrlTree([account ? '/espace' : '/connexion'])),
    catchError(() => of(router.createUrlTree(['/connexion']))),
  );
};

export const clientOnly: CanActivateFn = () => {
  const identity = inject(Identity);
  const router = inject(Router);
  if (identity.account()) return identity.account()?.role === 'CLIENT' || router.createUrlTree(['/espace']);
  return identity.refresh().pipe(
    map(account => account?.role === 'CLIENT' ? true : router.createUrlTree([account ? '/espace' : '/connexion'])),
    catchError(() => of(router.createUrlTree(['/connexion']))),
  );
};

export function errorMessage(error: unknown, fallback: string): string {
  if (!(error instanceof HttpErrorResponse)) return fallback;
  if (error.status === 401) return error.error?.detail ?? 'Votre session a expiré. Reconnectez-vous.';
  if (error.status === 413) return 'La configuration est trop volumineuse.';
  const detail: unknown = error.error?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const messages = detail.flatMap(item => typeof item?.msg === 'string'
      ? [String(item.msg).replace(/^Value error, /, '')] : []);
    if (messages.length) return [...new Set(messages)].join(' ');
  }
  return fallback;
}
