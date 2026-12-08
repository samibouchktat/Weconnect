import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { finalize } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { AutomationApi, type NotificationItem } from './automation-api';

@Component({
  imports:[ButtonModule, DatePipe, TagModule],
  changeDetection:ChangeDetectionStrategy.OnPush,
  template:`
    <div class="content-shell">
      <header class="page-header">
        <div>
          <h1>Notifications</h1>
          <p role="status">{{ unread() }} {{ unread() === 1 ? 'alerte non lue' : 'alertes non lues' }}</p>
        </div>
        <button pButton type="button" severity="secondary" [outlined]="true" [disabled]="loading()"
                (click)="load(offset())">Actualiser</button>
      </header>
      @if (error()) { <p role="alert" class="feedback error">{{ error() }}</p> }
      <div class="field-stack">
        @for (item of items().slice(0,20); track item.id) {
          <article class="form-card field-stack">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <h2 class="font-semibold">{{ item.title }}</h2>
              <p-tag [value]="severity[item.severity]" [severity]="item.severity === 'CRITICAL' ? 'danger' : item.severity === 'WARNING' ? 'warn' : 'info'"/>
            </div>
            <p class="whitespace-pre-wrap break-words">{{ item.message }}</p>
            <p class="muted text-sm">{{ item.rule_name }} · {{ item.device_name }} · {{ item.created_at | date:'short' }}</p>
            <div class="form-actions">
              @if (!item.read_at) { <span class="muted text-sm">Non lue</span> }
              <button pButton type="button" severity="secondary" [text]="true" [disabled]="marking()"
                      (click)="mark(item)">{{ item.read_at ? 'Marquer comme non lue' : 'Marquer comme lue' }}</button>
            </div>
          </article>
        } @empty {
          @if (loading()) { <p role="status">Chargement des alertes…</p> }
          @else if (!error()) { <p class="form-card muted">Aucune alerte interne reçue.</p> }
        }
      </div>
      <div class="form-actions section-space">
        @if (offset() > 0) {
          <button pButton type="button" severity="secondary" [outlined]="true" (click)="load(offset()-20)">Précédent</button>
        }
        @if (items().length > 20) {
          <button pButton type="button" severity="secondary" [outlined]="true" (click)="load(offset()+20)">Suivant</button>
        }
      </div>
    </div>
  `,
})
export class NotificationsPage {
  private readonly api = inject(AutomationApi);
  private readonly destroy = inject(DestroyRef);
  private socket?: WebSocket;
  private retry?: number;
  private destroyed = false;
  private refreshPending = false;
  protected readonly offset = signal(0);
  protected readonly items = signal<NotificationItem[]>([]);
  protected readonly unread = signal(0);
  protected readonly loading = signal(false);
  protected readonly marking = signal(false);
  protected readonly error = signal('');
  protected readonly severity = { INFO:'Information',WARNING:'Avertissement',CRITICAL:'Critique' };

  constructor() {
    this.load(0);
    this.connect();
    const refresh = window.setInterval(()=>this.load(this.offset()),15000);
    this.destroy.onDestroy(()=>{
      this.destroyed = true;
      window.clearInterval(refresh);
      window.clearTimeout(this.retry);
      this.socket?.close();
    });
  }

  protected load(offset: number) {
    if (offset < 0 || this.destroyed) return;
    if (this.loading()) { this.refreshPending = true; return; }
    this.loading.set(true);
    this.api.inbox(offset).pipe(takeUntilDestroyed(this.destroy),finalize(()=>{
      this.loading.set(false);
      if (this.refreshPending) {
        this.refreshPending = false;
        this.load(this.offset());
      }
    })).subscribe({
      next: response=> {
        this.error.set('');
        this.offset.set(offset);
        this.items.set(response.items);
        this.unread.set(response.unread);
      },
      error: error=>this.error.set(errorMessage(error,'Impossible de charger les alertes.')),
    });
  }

  protected mark(item:NotificationItem) {
    this.marking.set(true);
    this.api.mark(item.id,!item.read_at).pipe(takeUntilDestroyed(this.destroy),finalize(()=>this.marking.set(false))).subscribe({
      next: ()=>this.load(this.offset()),
      error: error=>this.error.set(errorMessage(error,'Impossible de mettre à jour l’alerte.')),
    });
  }

  private connect() {
    this.api.notificationTicket().pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: grant=> {
        const url = new URL('/ws',window.location.href);
        url.protocol = url.protocol==='https:' ? 'wss:' : 'ws:';
        const socket = new WebSocket(url);
        this.socket = socket;
        socket.onopen = ()=>socket.send(grant.ticket);
        socket.onmessage = (message:MessageEvent<string>)=>{
          const {type} = JSON.parse(message.data) as {type:string};
          if (type==='subscribed' || type==='notification.created') this.load(this.offset());
        };
        socket.onclose = ()=>this.reconnect();
      },
      error: error=>{ if (error.status !== 401 && error.status !== 403) this.reconnect(); },
    });
  }

  private reconnect() {
    if (!this.destroyed) this.retry=window.setTimeout(()=>this.connect(),4000);
  }
}
