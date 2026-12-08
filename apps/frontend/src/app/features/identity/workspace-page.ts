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
            <a routerLink="/administration/supervision" class="workspace-link">
              <span class="feature-icon pi pi-chart-line" aria-hidden="true"></span>
              <strong>Supervision technique</strong>
              <span>Consulter la disponibilité des services et le contrat OpenAPI.</span>
            </a>
            <a routerLink="/administration/equipements" class="workspace-link">
              <span class="feature-icon pi pi-list" aria-hidden="true"></span>
              <strong>Inventaire des équipements</strong>
              <span>Consulter les équipements des comptes clients.</span>
            </a>
            <a routerLink="/administration/audit" class="workspace-link">
              <span class="feature-icon pi pi-list-check" aria-hidden="true"></span>
              <strong>Audit et livraisons</strong>
              <span>Consulter les opérations et les compteurs de notifications.</span>
            </a>
            <a routerLink="/administration/tableaux" class="workspace-link">
              <span class="feature-icon pi pi-th-large" aria-hidden="true"></span>
              <strong>Supervision des tableaux</strong>
              <span>Consulter les volumes de configuration.</span>
            </a>
          } @else {
            <a routerLink="/tableaux" class="workspace-link">
              <span class="feature-icon pi pi-th-large" aria-hidden="true"></span>
              <strong>Tableaux de bord</strong>
              <span>Composer et consulter vos tableaux de bord.</span>
            </a>
            <a routerLink="/regles" class="workspace-link">
              <span class="feature-icon pi pi-bolt" aria-hidden="true"></span>
              <strong>Automatisations</strong>
              <span>Créer et tester des règles à partir de vos mesures.</span>
            </a>
            <a routerLink="/notifications" class="workspace-link">
              <span class="feature-icon pi pi-bell" aria-hidden="true"></span>
              <strong>Notifications</strong>
              <span>Consulter les alertes générées par vos règles.</span>
            </a>
            <a routerLink="/equipements" class="workspace-link">
              <span class="feature-icon pi pi-list" aria-hidden="true"></span>
              <strong>Mes équipements</strong>
              <span>Enregistrer et configurer vos équipements IoT.</span>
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
