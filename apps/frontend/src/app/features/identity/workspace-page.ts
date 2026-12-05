import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Identity } from '../../core/identity';

@Component({
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (identity.account(); as account) {
      <div class="content-shell">
        <header class="page-header">
          <div>
            <h1>{{ account.role === 'ADMIN' ? 'Administration' : 'Espace client' }}</h1>
            <p>Bonjour {{ account.first_name }}.</p>
          </div>
        </header>
        <div class="workspace-grid">
          @if (account.role === 'ADMIN') {
            <a routerLink="/clients" class="workspace-link">
              <span class="feature-icon pi pi-users" aria-hidden="true"></span>
              <strong>Comptes clients</strong>
              <span>Créer, rechercher et suspendre les comptes.</span>
            </a>
          }
          <a routerLink="/profils" class="workspace-link">
            <span class="feature-icon pi pi-box" aria-hidden="true"></span>
            <strong>{{ account.role === 'ADMIN' ? 'Profils publics' : 'Profils d’équipements' }}</strong>
            <span>{{ account.role === 'ADMIN' ? 'Configurer les modèles du catalogue.' : 'Consulter le catalogue et gérer vos modèles privés.' }}</span>
          </a>
          <a routerLink="/mon-compte" class="workspace-link">
            <span class="feature-icon pi pi-user" aria-hidden="true"></span>
            <strong>Mon compte</strong>
            <span>Modifier votre profil ou votre mot de passe.</span>
          </a>
        </div>
      </div>
    }
  `,
})
export class WorkspacePage {
  protected readonly identity = inject(Identity);
}
