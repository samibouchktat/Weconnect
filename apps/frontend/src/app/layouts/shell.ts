import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { finalize } from 'rxjs';

import { Identity, errorMessage } from '../core/identity';

@Component({
  selector: 'wc-shell',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <a class="skip-link" href="#main-content" (click)="$event.preventDefault(); content.focus()">Aller au contenu</a>
    <div class="shell">
      <aside class="sidebar">
        <a class="brand" routerLink="/espace">
          <img src="/favicon.svg" alt="" width="44" height="44">
          <span>WE<span class="brand-accent">Connect</span><small>Console IoT</small></span>
        </a>
        @if (identity.account(); as account) {
          <nav aria-label="Navigation principale">
            <a routerLink="/espace" routerLinkActive="active" ariaCurrentWhenActive="page">
              <i class="pi pi-home" aria-hidden="true"></i> Mon espace
            </a>
            @if (account.role === 'ADMIN') {
              <a routerLink="/clients" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-users" aria-hidden="true"></i> Comptes clients
              </a>
              <a routerLink="/administration/supervision" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-chart-line" aria-hidden="true"></i> Supervision technique
              </a>
              <a routerLink="/administration/equipements" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-list" aria-hidden="true"></i> Inventaire des équipements
              </a>
              <a routerLink="/administration/tableaux" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-th-large" aria-hidden="true"></i> Supervision des tableaux
              </a>
              <a routerLink="/administration/audit" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-list-check" aria-hidden="true"></i> Audit et livraisons
              </a>
              <a routerLink="/administration/regles" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-bolt" aria-hidden="true"></i> Supervision des règles
              </a>
              <a routerLink="/administration/protocoles" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-sitemap" aria-hidden="true"></i> Protocoles
              </a>
            } @else {
              <a routerLink="/tableaux" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-th-large" aria-hidden="true"></i> Tableaux de bord
              </a>
              <a routerLink="/regles" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-bolt" aria-hidden="true"></i> Automatisations
              </a>
              <a routerLink="/notifications" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-bell" aria-hidden="true"></i> Notifications
              </a>
              <a routerLink="/equipements" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-list" aria-hidden="true"></i> Mes équipements
              </a>
              <a routerLink="/protocoles" routerLinkActive="active" ariaCurrentWhenActive="page">
                <i class="pi pi-sitemap" aria-hidden="true"></i> Protocoles
              </a>
            }
            <a routerLink="/profils" routerLinkActive="active" ariaCurrentWhenActive="page">
              <i class="pi pi-box" aria-hidden="true"></i> Profils d’équipements
            </a>
            <a routerLink="/mon-compte" routerLinkActive="active" ariaCurrentWhenActive="page">
              <i class="pi pi-user" aria-hidden="true"></i> Mon compte
            </a>
            <button type="button" class="nav-logout" [disabled]="loggingOut()" (click)="logout()">
              <i class="pi pi-sign-out" aria-hidden="true"></i> Se déconnecter
            </button>
          </nav>
        }
        <div class="environment"><span aria-hidden="true"></span> Développement local</div>
      </aside>
      <main #content id="main-content" tabindex="-1">
        @if (logoutError()) { <p class="feedback error mx-5 mt-4" role="alert">{{ logoutError() }}</p> }
        <router-outlet />
      </main>
    </div>
  `,
})
export class Shell {
  private readonly router = inject(Router);
  protected readonly identity = inject(Identity);
  protected readonly logoutError = signal('');
  protected readonly loggingOut = signal(false);

  protected logout(): void {
    this.logoutError.set('');
    this.loggingOut.set(true);
    this.identity.signOut().pipe(finalize(() => this.loggingOut.set(false))).subscribe({
      next: () => void this.router.navigateByUrl('/connexion'),
      error: error => this.logoutError.set(errorMessage(error, 'La déconnexion a échoué. Réessayez.')),
    });
  }
}
