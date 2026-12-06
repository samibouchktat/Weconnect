import { ChangeDetectionStrategy, Component, input, signal } from '@angular/core';
import { ButtonModule } from 'primeng/button';

import { type Device, type DeviceCredential } from './device-api';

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
      @if (credential().usable && device().protocol_id === 'mqtt') {
        <p>Utilisez l’identifiant comme nom d’utilisateur et comme ID client MQTT, puis publiez sur ce sujet.</p>
        <code class="break-all">weconnect/devices/{{ device().id }}/telemetry</code>
      } @else if (credential().usable && device().protocol_id === 'http') {
        <p>Envoyez vos mesures en POST à <code>/iot/v1/telemetry</code>. Utilisez l’identifiant dans
          <code>X-Device-Id</code> et le secret comme jeton <code>Authorization: Bearer</code>.</p>
      } @else if (credential().usable) {
        <p>Utilisez l’adaptateur {{ device().protocol_id }} avec les identifiants ci-dessus.</p>
      } @else {
        <p class="muted">L’équipement est enregistré. Vérifiez l’activation et la disponibilité du protocole avant de vous connecter.</p>
      }
    </section>
  `,
})
export class CredentialPanel {
  readonly credential = input.required<DeviceCredential>();
  readonly device = input.required<Device>();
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
