import { registerLocaleData } from '@angular/common';
import { provideHttpClient } from '@angular/common/http';
import localeFr from '@angular/common/locales/fr';
import { LOCALE_ID } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';
import Aura from '@primeuix/themes/aura';
import { providePrimeNG } from 'primeng/config';

import { Shell } from './app/layouts/shell';

registerLocaleData(localeFr);

bootstrapApplication(Shell, {
  providers: [
    { provide: LOCALE_ID, useValue: 'fr' },
    provideHttpClient(),
    providePrimeNG({ theme: { preset: Aura, options: { darkModeSelector: false } } }),
    provideRouter([
      { path: '', pathMatch: 'full', redirectTo: 'etat' },
      {
        path: 'etat',
        title: 'WEConnect | État des services',
        loadComponent: () => import('./app/features/status/status-page').then(m => m.StatusPage),
      },
      { path: '**', redirectTo: 'etat' },
    ]),
  ],
}).catch((error: unknown) => console.error('Démarrage de WEConnect impossible', error));
