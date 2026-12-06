import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { finalize } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { DeviceApi, type Protocol } from './device-api';

@Component({
  imports: [ButtonModule, TagModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="content-shell">
      <header class="page-header">
        <div><h1>Protocoles</h1><p>Autorisation d’enregistrement, installation et disponibilité des adaptateurs.</p></div>
        @if (admin) {
        <button pButton type="button" severity="secondary" [outlined]="true" [loading]="busy()" (click)="sync()">
          <i class="pi pi-refresh" pButtonIcon aria-hidden="true"></i><span pButtonLabel>Synchroniser le Gateway</span>
        </button>
        }
      </header>
      @if (error()) { <p class="feedback error" role="alert">{{ error() }}</p> }
      @if (message()) { <p class="feedback success" role="status">{{ message() }}</p> }
      <section class="form-card" aria-label="Catalogue des protocoles" [attr.aria-busy]="busy()">
        @if (protocols().length) {
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th scope="col">Nom</th><th scope="col">Catalogue</th><th scope="col">Adaptateur</th>
                <th scope="col">Disponibilité</th>@if (admin) { <th scope="col">Action</th> }</tr></thead>
              <tbody>
                @for (item of protocols(); track item.id) {
                  <tr>
                    <th scope="row">{{ item.name }} @if (item.version) { <small>{{ item.version }}</small> }</th>
                    <td><p-tag [value]="item.enabled ? 'Activé' : 'Désactivé'" [severity]="item.enabled ? 'success' : 'secondary'" /></td>
                    <td>{{ item.installed === true ? 'Installé' : item.installed === false ? 'Non installé' : 'État inconnu' }}</td>
                    <td>
                      {{ item.available ? 'Disponible' : 'Indisponible' }}
                      @if (!item.configuration_supported) { <p class="muted">Schéma non pris en charge</p> }
                    </td>
                    @if (admin) {
                    <td>
                      <button pButton type="button" severity="secondary" [text]="true" [disabled]="busy()"
                              (click)="update(item)" [attr.aria-label]="(item.enabled ? 'Désactiver ' : 'Activer ') + item.name">
                        {{ item.enabled ? 'Désactiver' : 'Activer' }}
                      </button>
                    </td>
                    }
                  </tr>
                }
              </tbody>
            </table>
          </div>
        } @else if (!busy() && !error()) { <p class="empty-state">Aucun protocole inscrit au catalogue.</p> }
      </section>
    </div>
  `,
})
export class ProtocolList {
  private readonly api = inject(DeviceApi);
  protected readonly admin = inject(ActivatedRoute).snapshot.data['admin'] === true;
  protected readonly protocols = signal<Protocol[]>([]);
  protected readonly error = signal('');
  protected readonly message = signal('');
  protected readonly busy = signal(true);

  constructor() {
    this.api.protocols(this.admin).pipe(finalize(() => this.busy.set(false))).subscribe({
      next: result => this.protocols.set(result),
      error: error => this.error.set(errorMessage(error, 'Impossible de charger le catalogue.')),
    });
  }

  protected sync(): void {
    this.busy.set(true);
    this.error.set('');
    this.message.set('');
    this.api.synchronize().pipe(finalize(() => this.busy.set(false))).subscribe({
      next: protocols => {
        this.protocols.set(protocols);
        this.message.set('Catalogue synchronisé.');
      },
      error: error => this.error.set(errorMessage(error, 'Impossible de synchroniser le catalogue.')),
    });
  }

  protected update(item: Protocol): void {
    this.busy.set(true);
    this.error.set('');
    this.message.set('');
    this.api.setEnabled(item.id, !item.enabled).pipe(finalize(() => this.busy.set(false))).subscribe({
      next: protocol => {
        this.protocols.update(current => current.map(entry => entry.id === protocol.id ? protocol : entry));
        this.message.set(protocol.enabled ? 'Protocole activé.' : 'Protocole désactivé.');
      },
      error: error => this.error.set(errorMessage(error, 'Impossible de modifier le protocole.')),
    });
  }
}
