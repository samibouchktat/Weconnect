import { ChangeDetectionStrategy, Component, input, signal } from '@angular/core';
import { ButtonModule } from 'primeng/button';

import { type DeviceCredential } from './device-api';

@Component({
  selector: 'wc-device-credential',
  imports: [ButtonModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="form-card field-stack section-space" aria-labelledby="credential-title">
      <h2 id="credential-title">Identifiants de l’équipement</h2>
      <p>Copiez le secret maintenant. Il ne sera plus affiché après avoir quitté cette page.</p>
      <label class="field">Identifiant <input readonly [value]="credential().identifier"></label>
      <label class="field">Secret <input readonly [value]="credential().secret" autocomplete="off"></label>
      <div class="form-actions">
        <button pButton type="button" severity="secondary" [outlined]="true" (click)="copy()">Copier le secret</button>
        @if (copied()) { <span role="status">{{ copied() }}</span> }
      </div>
      <p class="muted">L’équipement est enregistré. La connexion attend l’installation de l’adaptateur et son provisioning.</p>
    </section>
  `,
})
export class CredentialPanel {
  readonly credential = input.required<DeviceCredential>();
  protected readonly copied = signal('');

  protected async copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(this.credential().secret);
      this.copied.set('Secret copié.');
    } catch {
      this.copied.set('Sélectionnez le secret pour le copier.');
    }
  }
}
