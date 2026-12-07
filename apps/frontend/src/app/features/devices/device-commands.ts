import { DatePipe } from '@angular/common';
import { HttpClient, HttpParams } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, DestroyRef, effect, inject, input, signal } from '@angular/core';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { Subscription, finalize } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { type CommandDefinition, type CommandParameter } from '../profiles/profile-types';

type Scalar = number | boolean | string;
type Value = Scalar | {lat: number; lon: number};
type State = 'PENDING' | 'DISPATCHED' | 'SUCCEEDED' | 'FAILED' | 'EXPIRED';

interface HistoryItem {
  id: string;
  command_label: string;
  status: State;
  created_at: string;
  expires_at: string;
  completed_at: string | null;
}

interface Fields {
  rule: CommandParameter;
  value: FormControl<Scalar | null>;
  lat: FormControl<number | null>;
  lon: FormControl<number | null>;
}

interface Preparation {
  command_key: string;
  parameters: Record<string, Value>;
  expires_in: number;
  request_id: string;
}

@Component({
  selector: 'wc-device-commands',
  imports: [ButtonModule, DatePipe, ReactiveFormsModule, TagModule],
  templateUrl: './device-commands.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeviceCommands {
  readonly deviceId = input.required<string>();
  readonly definitions = input.required<readonly CommandDefinition[]>();
  readonly canSend = input.required<boolean>();
  readonly revision = input.required<number>();
  protected readonly rows = signal<HistoryItem[]>([]);
  protected readonly selected = new FormControl('', {nonNullable: true});
  protected readonly duration = new FormControl(60, {nonNullable: true});
  protected readonly fields = signal<Fields[]>([]);
  protected readonly prepared = signal<Preparation | null>(null);
  protected readonly error = signal('');
  protected readonly message = signal('');
  protected readonly sending = signal(false);
  protected readonly loading = signal(false);
  protected readonly offset = signal(0);
  protected readonly nextPage = signal(false);
  protected readonly pageSize = 10;
  protected readonly labels: Record<State, string> = {
    PENDING: 'En attente',
    DISPATCHED: 'Transmise',
    SUCCEEDED: 'Confirmée',
    FAILED: 'Échouée',
    EXPIRED: 'Expirée',
  };
  private readonly http = inject(HttpClient);
  private history?: Subscription;
  private submission?: Subscription;

  constructor() {
    effect(() => this.selectCommand(this.definitions()[0]?.key ?? ''));
    effect(() => {
      this.revision();
      this.load(this.deviceId(), this.offset());
    });
    effect(onCleanup => {
      if (!this.rows().some(item => item.status === 'PENDING' || item.status === 'DISPATCHED')) return;
      const interval = window.setInterval(() => this.load(this.deviceId(), this.offset()), 2500);
      onCleanup(() => window.clearInterval(interval));
    });
    inject(DestroyRef).onDestroy(() => {
      this.history?.unsubscribe();
      this.submission?.unsubscribe();
    });
  }

  protected selectCommand(key: string): void {
    this.selected.setValue(key);
    this.prepared.set(null);
    const definition = this.definitions().find(item => item.key === key);
    this.fields.set((definition?.parameters ?? []).map(rule => ({
      rule,
      value: new FormControl<Scalar | null>(null),
      lat: new FormControl<number | null>(null),
      lon: new FormControl<number | null>(null),
    })));
  }

  protected prepare(): void {
    this.error.set('');
    this.message.set('');
    const commandKey = this.selected.value;
    if (!this.canSend() || !commandKey) return;
    const expires = this.duration.value;
    if (!Number.isInteger(expires) || expires < 10 || expires > 300) {
      this.error.set('Saisissez une échéance entière entre 10 et 300 secondes.');
      return;
    }
    const parameters: Record<string, Value> = {};
    for (const field of this.fields()) {
      const {rule} = field;
      let value: Value | null = field.value.value;
      if (rule.data_type === 'LOCATION') {
        const lat = field.lat.value;
        const lon = field.lon.value;
        if ((lat === null) !== (lon === null)) {
          this.error.set(`Renseignez les deux coordonnées pour ${rule.label}.`);
          return;
        }
        value = lat === null || lon === null ? null : {lat, lon};
      }
      if (value === null || value === '') {
        if (rule.required) {
          this.error.set(`Le paramètre ${rule.label} est requis.`);
          return;
        }
      } else {
        parameters[rule.key] = value;
      }
    }
    this.prepared.set({command_key: commandKey, parameters, expires_in: expires, request_id: crypto.randomUUID()});
  }

  protected send(): void {
    const draft = this.prepared();
    if (!draft || !this.canSend() || this.sending()) return;
    this.error.set('');
    this.sending.set(true);
    this.submission = this.http.post<HistoryItem>(this.url(this.deviceId()), draft).pipe(
      finalize(() => this.sending.set(false)),
    ).subscribe({
      next: () => {
        this.prepared.set(null);
        this.message.set('Commande enregistrée. Confirmation attendue de l’équipement.');
        this.offset.set(0);
        this.load(this.deviceId(), 0);
      },
      error: error => this.error.set(errorMessage(error, 'Envoi impossible. Vous pouvez réessayer.')),
    });
  }

  protected readonly severity = (status: State) => {
    if (status === 'SUCCEEDED') return 'success';
    if (status === 'FAILED') return 'danger';
    if (status === 'EXPIRED') return 'secondary';
    return status === 'DISPATCHED' ? 'info' : 'warn';
  };

  protected refresh(): void { this.load(this.deviceId(), this.offset()); }

  private load(id: string, offset: number): void {
    this.history?.unsubscribe();
    this.loading.set(true);
    const params = new HttpParams().set('offset', offset).set('limit', this.pageSize + 1);
    this.history = this.http.get<HistoryItem[]>(this.url(id), {params}).pipe(
      finalize(() => this.loading.set(false)),
    ).subscribe({
      next: rows => {
        this.rows.set(rows.slice(0, this.pageSize));
        this.nextPage.set(rows.length > this.pageSize);
      },
      error: error => this.error.set(errorMessage(error, 'Impossible de charger les commandes.')),
    });
  }

  private url(id: string): string { return `/api/v1/devices/${id}/commands`; }
}
