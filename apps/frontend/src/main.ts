import { registerLocaleData } from '@angular/common';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import localeFr from '@angular/common/locales/fr';
import { LOCALE_ID } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';
import Aura from '@primeuix/themes/aura';
import { providePrimeNG } from 'primeng/config';

import { App } from './app/app';
import { adminOnly, clientOnly, identityInterceptor, signedIn } from './app/core/identity';

registerLocaleData(localeFr);

bootstrapApplication(App, {
  providers: [
    { provide: LOCALE_ID, useValue: 'fr' },
    provideHttpClient(withInterceptors([identityInterceptor])),
    providePrimeNG({ theme: { preset: Aura, options: { darkModeSelector: false } } }),
    provideRouter([
      { path: '', pathMatch: 'full', redirectTo: 'espace' },
      { path: 'etat', pathMatch: 'full', redirectTo: 'administration/supervision' },
      {
        path: 'connexion',
        loadComponent: () => import('./app/layouts/auth-layout').then(m => m.AuthLayout),
        children: [{
          path: '',
          title: 'WEConnect | Connexion',
          loadComponent: () => import('./app/features/identity/login-page').then(m => m.LoginPage),
        }],
      },
      {
        path: '',
        loadComponent: () => import('./app/layouts/shell').then(m => m.Shell),
        canActivateChild: [signedIn],
        children: [
          {
            path: 'espace',
            title: 'WEConnect | Mon espace',
            loadComponent: () => import('./app/features/identity/workspace-page').then(m => m.WorkspacePage),
          },
          {
            path: 'mon-compte',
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
            path: 'regles',
            canActivate: [clientOnly],
            title: 'WEConnect | Automation Studio',
            loadComponent: () => import('./app/features/automation/rules-page').then(m => m.RulesPage),
          },
          {
            path: 'notifications',
            canActivate: [clientOnly],
            title: 'WEConnect | Notifications',
            loadComponent: () => import('./app/features/automation/notifications-page').then(m => m.NotificationsPage),
          },
          {
            path: 'administration/audit',
            canActivate: [adminOnly],
            title: 'WEConnect | Audit et livraisons',
            loadComponent: () => import('./app/features/operations/operations-page').then(m => m.OperationsPage),
          },
          {
            path: 'administration/regles',
            canActivate: [adminOnly],
            data: {admin:true},
            title: 'WEConnect | Supervision des règles',
            loadComponent: () => import('./app/features/automation/rules-page').then(m => m.RulesPage),
          },
          {
            path: 'tableaux',
            canActivate: [clientOnly],
            title: 'WEConnect | Tableaux de bord',
            loadComponent: () => import('./app/features/dashboards/dashboard-home').then(m => m.DashboardHome),
          },
          {
            path: 'tableaux/:id',
            canActivate: [clientOnly],
            title: 'WEConnect | Dashboard Studio',
            loadComponent: () => import('./app/features/dashboards/dashboard-studio').then(m => m.DashboardStudio),
          },
          {
            path: 'administration/tableaux',
            canActivate: [adminOnly],
            data: {admin: true},
            title: 'WEConnect | Supervision des tableaux',
            loadComponent: () => import('./app/features/dashboards/dashboard-home').then(m => m.DashboardHome),
          },
          {
            path: 'equipements/ajouter',
            canActivate: [clientOnly],
            title: 'WEConnect | Ajouter un équipement',
            loadComponent: () => import('./app/features/devices/device-wizard').then(m => m.DeviceWizard),
          },
          {
            path: 'equipements/:id',
            canActivate: [clientOnly],
            title: 'WEConnect | Détail équipement',
            loadComponent: () => import('./app/features/devices/device-detail').then(m => m.DeviceDetail),
          },
          {
            path: 'equipements',
            canActivate: [clientOnly],
            title: 'WEConnect | Mes équipements',
            loadComponent: () => import('./app/features/devices/device-list').then(m => m.DeviceList),
          },
          {
            path: 'administration/equipements',
            canActivate: [adminOnly],
            data: { admin: true },
            title: 'WEConnect | Inventaire des équipements',
            loadComponent: () => import('./app/features/devices/device-list').then(m => m.DeviceList),
          },
          {
            path: 'administration/protocoles',
            canActivate: [adminOnly],
            data: { admin: true },
            title: 'WEConnect | Administration des protocoles',
            loadComponent: () => import('./app/features/devices/protocol-list').then(m => m.ProtocolList),
          },
          {
            path: 'protocoles',
            title: 'WEConnect | Catalogue des protocoles',
            loadComponent: () => import('./app/features/devices/protocol-list').then(m => m.ProtocolList),
          },
          {
            path: 'profils',
            title: 'WEConnect | Profils d’équipements',
            loadComponent: () => import('./app/features/profiles/profiles-page').then(m => m.ProfilesPage),
          },
          {
            path: 'administration/supervision',
            canActivate: [adminOnly],
            title: 'WEConnect | Supervision technique',
            loadComponent: () => import('./app/features/status/status-page').then(m => m.StatusPage),
          },
        ],
      },
      { path: '**', redirectTo: 'espace' },
    ]),
  ],
}).catch((error: unknown) => console.error('Démarrage de WEConnect impossible', error));
