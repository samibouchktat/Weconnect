import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

@Component({
  selector: 'wc-shell',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <a class="skip-link" href="#main-content">Aller au contenu</a>
    <div class="shell">
      <aside class="sidebar">
        <a class="brand" routerLink="/etat">
          <img src="/favicon.svg" alt="" width="44" height="44">
          <span>WE<span class="brand-accent">Connect</span><small>Console IoT</small></span>
        </a>
        <nav aria-label="Navigation principale">
          <a routerLink="/etat" routerLinkActive="active" ariaCurrentWhenActive="page">
            <i class="pi pi-chart-line" aria-hidden="true"></i>
            État des services
          </a>
          <a href="/api/v1/openapi.json">
            <i class="pi pi-file" aria-hidden="true"></i>
            Contrat OpenAPI
          </a>
        </nav>
        <div class="environment"><span aria-hidden="true"></span> Développement local</div>
      </aside>
      <main id="main-content" tabindex="-1">
        <router-outlet />
      </main>
    </div>
  `,
})
export class Shell {}
