import { DatePipe } from '@angular/common';
import { HttpClient, HttpParams } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, DestroyRef, effect, inject, input, output, signal } from '@angular/core';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { Subscription } from 'rxjs';

import { errorMessage } from '../../core/identity';

type Value = string | number | boolean | {lat: number; lon: number};

interface Measurement {
  id: string;
  key: string;
  value: Value;
  measured_at: string;
}

interface History {
  items: Measurement[];
  next_cursor: string | null;
}

@Component({
  selector: 'wc-device-telemetry',
  imports: [ButtonModule, DatePipe, ReactiveFormsModule],
  template: `
    <section class="form-card field-stack section-space" aria-labelledby="telemetry-title">
      <div class="section-heading">
        <div>
          <h2 id="telemetry-title">Télémétrie</h2>
          <p class="muted" role="status">{{ connected() ? 'Temps réel connecté' : 'Historique disponible sur actualisation' }}</p>
        </div>
        <button pButton type="button" severity="secondary" [outlined]="true" (click)="refresh()">Actualiser</button>
      </div>
      @if (error()) { <p class="feedback error" role="alert">{{ error() }}</p> }
      @if (latest().length) {
        <h3>Dernières valeurs</h3>
        <dl class="device-summary">
          @for (item of latest(); track item.key) {
            <div><dt>{{ item.key }}</dt><dd>{{ format(item.value) }}</dd></div>
          }
        </dl>
      }
      <h3>Historique</h3>
      <form class="search-row" (submit)="$event.preventDefault(); refreshHistory()">
        <label class="field">Clé de mesure
          <input [formControl]="key" maxlength="64" placeholder="Toutes les mesures">
        </label>
        <label class="field">Depuis <input type="datetime-local" [formControl]="from"></label>
        <label class="field">Jusqu’au <input type="datetime-local" [formControl]="to"></label>
        <button pButton type="submit" severity="secondary" [outlined]="true" [loading]="loading()">Filtrer</button>
      </form>
      @if (history().length) {
        <div class="table-scroll">
          <table class="data-table">
            <thead><tr><th scope="col">Mesure</th><th scope="col">Valeur</th><th scope="col">Horodatage</th></tr></thead>
            <tbody>
              @for (item of history(); track item.id) {
                <tr><th scope="row">{{ item.key }}</th><td>{{ format(item.value) }}</td>
                  <td>{{ item.measured_at | date:'medium' }}</td></tr>
              }
            </tbody>
          </table>
        </div>
        @if (cursor()) {
          <button pButton type="button" severity="secondary" [outlined]="true" [loading]="loading()"
                  (click)="refreshHistory(cursor())">Voir plus</button>
        }
      } @else if (!loading() && !error()) {
        <p class="empty-state">Aucune mesure pour cette période.</p>
      }
    </section>
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeviceTelemetry {
  readonly deviceId = input.required<string>();
  readonly updated = output<void>();
  readonly commandsUpdated = output<void>();
  protected readonly connected = signal(false);
  protected readonly latest = signal<Measurement[]>([]);
  protected readonly history = signal<Measurement[]>([]);
  protected readonly cursor = signal<string | null>(null);
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  protected readonly key = new FormControl('', {nonNullable: true});
  protected readonly from = new FormControl('', {nonNullable: true});
  protected readonly to = new FormControl('', {nonNullable: true});
  private readonly http = inject(HttpClient);
  private requests = new Subscription();
  private historyRequest?: Subscription;
  private latestRequest?: Subscription;
  private socket?: WebSocket;
  private retry?: number;
  private debounce?: number;
  private destroyed = false;

  constructor() {
    effect(() => {
      const id = this.deviceId();
      this.cleanup();
      this.error.set('');
      this.latest.set([]);
      this.history.set([]);
      this.cursor.set(null);
      this.refresh();
      this.connect(id);
    });
    inject(DestroyRef).onDestroy(() => {
      this.destroyed = true;
      this.cleanup();
    });
  }

  protected format(value: Value): string {
    if (typeof value === 'object') return `${value.lat}, ${value.lon}`;
    if (typeof value === 'boolean') return value ? 'Vrai' : 'Faux';
    return String(value);
  }

  protected refresh(): void {
    this.refreshHistory();
    const id = this.deviceId();
    this.latestRequest?.unsubscribe();
    this.latestRequest = this.http.get<Measurement[]>(`/api/v1/devices/${id}/telemetry/latest`).subscribe({
      next: items => this.latest.set(items),
      error: error => this.error.set(errorMessage(error, 'Impossible de lire les dernières valeurs.')),
    });
  }

  protected refreshHistory(cursor?: string | null): void {
    this.historyRequest?.unsubscribe();
    const id = this.deviceId();
    this.loading.set(true);
    this.error.set('');
    let params = new HttpParams();
    const key = this.key.value.trim();
    const from = this.from.value;
    const to = this.to.value;
    if (key) params = params.set('key', key);
    if (from) params = params.set('from', new Date(from).toISOString());
    if (to) params = params.set('to', new Date(to).toISOString());
    if (cursor) params = params.set('cursor', cursor);
    this.historyRequest = this.http.get<History>(`/api/v1/devices/${id}/telemetry`, {params}).subscribe({
      next: result => {
        this.history.set(cursor ? [...this.history(), ...result.items] : result.items);
        this.cursor.set(result.next_cursor);
        this.loading.set(false);
      },
      error: error => {
        this.error.set(errorMessage(error, 'Impossible de charger l’historique.'));
        this.loading.set(false);
      },
    });
  }

  private connect(id: string): void {
    let retryMs = 1500;
    const request = this.http.post<{ticket: string}>('/api/v1/ws-ticket', {device_id: id}).subscribe({
      next: grant => {
        const url = new URL('/ws', window.location.href);
        url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
        const socket = new WebSocket(url);
        this.socket = socket;
        socket.onopen = () => socket.send(grant.ticket);
        socket.onmessage = (message: MessageEvent<string>) => {
          const data = JSON.parse(message.data) as {type: string};
          if (data.type === 'subscribed') {
            this.connected.set(true);
            this.refresh();
            this.updated.emit();
            this.commandsUpdated.emit();
          } else if (data.type === 'command.updated') {
            this.commandsUpdated.emit();
          } else if (data.type === 'telemetry.updated' && this.debounce === undefined) {
            this.debounce = window.setTimeout(() => {
              this.debounce = undefined;
              this.refresh();
              this.updated.emit();
            }, 250);
          }
        };
        socket.onclose = event => {
          this.connected.set(false);
          if (event.code === 1008 && !this.destroyed) retryMs = 4000;
          this.scheduleRetry(id, retryMs);
        };
      },
      error: error => {
        this.connected.set(false);
        if (error.status !== 401 && error.status !== 403 && error.status !== 404) this.scheduleRetry(id, 5000);
      },
    });
    this.requests.add(request);
  }

  private scheduleRetry(id: string, delay: number): void {
    if (this.destroyed || id !== this.deviceId()) return;
    window.clearTimeout(this.retry);
    this.retry = window.setTimeout(() => this.connect(id), delay);
  }

  private cleanup(): void {
    window.clearTimeout(this.retry);
    window.clearTimeout(this.debounce);
    this.debounce = undefined;
    this.requests.unsubscribe();
    this.requests = new Subscription();
    this.historyRequest?.unsubscribe();
    this.latestRequest?.unsubscribe();
    if (this.socket) {
      this.socket.onclose = null;
      this.socket.close();
      this.socket = undefined;
    }
    this.connected.set(false);
  }
}
