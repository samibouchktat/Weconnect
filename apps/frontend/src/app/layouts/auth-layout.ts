import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  selector: 'wc-auth-layout',
  imports: [RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './auth-layout.css',
  template: `
    <div class="auth-layout">
      <header class="auth-brand">
        <div class="brand-lockup">
          <img src="/favicon.svg" width="48" height="48" alt="">
          <span>WE<span class="brand-accent">Connect</span></span>
        </div>
        <p>Plateforme IoT</p>
        <div class="auth-network" aria-hidden="true">
          <span class="network-node network-node--center"><i class="pi pi-sitemap"></i></span>
          <span class="network-node network-node--sensor"><i class="pi pi-wave-pulse"></i></span>
          <span class="network-node network-node--device"><i class="pi pi-box"></i></span>
          <span class="network-node network-node--link"><i class="pi pi-wifi"></i></span>
        </div>
      </header>
      <main class="auth-content">
        <router-outlet />
      </main>
    </div>
  `,
})
export class AuthLayout {}
