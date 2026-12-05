import { registerLocaleData } from '@angular/common';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import localeFr from '@angular/common/locales/fr';
import { LOCALE_ID } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';
import Aura from '@primeuix/themes/aura';
import { providePrimeNG } from 'primeng/config';

import { adminOnly, identityInterceptor, signedIn } from './app/core/identity';
import { Shell } from './app/layouts/shell';

registerLocaleData(localeFr);

bootstrapApplication(Shell, {
  providers: [
    { provide: LOCALE_ID, useValue: 'fr' },
    provideHttpClient(withInterceptors([identityInterceptor])),
    providePrimeNG({ theme: { preset: Aura, options: { darkModeSelector: false } } }),
    provideRouter([
      { path: '', pathMatch: 'full', redirectTo: 'etat' },
      {
        path: 'etat',
        title: 'WEConnect | État des services',
        loadComponent: () => import('./app/features/status/status-page').then(m => m.StatusPage),
      },
      {
        path: 'connexion',
        title: 'WEConnect | Connexion',
        loadComponent: () => import('./app/features/identity/login-page').then(m => m.LoginPage),
      },
      {
        path: 'espace',
        canActivate: [signedIn],
        title: 'WEConnect | Mon espace',
        loadComponent: () => import('./app/features/identity/workspace-page').then(m => m.WorkspacePage),
      },
      {
        path: 'mon-compte',
        canActivate: [signedIn],
        title: 'WEConnect | Mon compte',
        loadComponent: () => import('./app/features/identity/account-page').then(m => m.AccountPage),
      },
      {
        path: 'clients',
        canActivate: [adminOnly],
        title: 'WEConnect | Comptes clients',
        loadComponent: () => import('./app/features/identity/clients-page').then(m => m.ClientsPage),
      },
      {
        path: 'profils',
        canActivate: [signedIn],
        title: 'WEConnect | Profils d’équipements',
        loadComponent: () => import('./app/features/profiles/profiles-page').then(m => m.ProfilesPage),
      },
      { path: '**', redirectTo: 'etat' },
    ]),
  ],
}).catch((error: unknown) => console.error('Démarrage de WEConnect impossible', error));
