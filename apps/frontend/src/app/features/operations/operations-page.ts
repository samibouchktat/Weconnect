import { DatePipe } from '@angular/common';
import { HttpClient, HttpParams } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { finalize } from 'rxjs';

import { errorMessage } from '../../core/identity';

interface AuditEntry {
  id: string;
  actor_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  result: string;
  correlation_id: string;
  created_at: string;
}

type DeliveryKey = 'pending' | 'retry_pending' | 'accepted' | 'failed';
type DeliveryCounts = Record<DeliveryKey, number>;
interface DeliveryOverview { since: string | null; email: DeliveryCounts; in_app: DeliveryCounts }
type Filter = { action: string; result: string; correlation: string };

@Component({
  imports:[ButtonModule, DatePipe, FormsModule, TagModule],
  templateUrl:'./operations-page.html',
  changeDetection:ChangeDetectionStrategy.OnPush,
})
export class OperationsPage {
  private readonly http = inject(HttpClient);
  private readonly destroy = inject(DestroyRef);
  private applied: Filter = {action:'',result:'',correlation:''};
  protected readonly deliveries = signal<DeliveryOverview|null>(null);
  protected readonly rows = signal<AuditEntry[]>([]);
  protected readonly loading = signal(false);
  protected readonly loadingDeliveries = signal(false);
  protected readonly error = signal('');
  protected readonly deliveryError = signal('');
  protected readonly offset = signal(0);
  protected readonly pageSize = 20;
  protected hours = 24;
  protected draft: Filter = {...this.applied};
  protected readonly results: Partial<Record<string,string>> = {
    SUCCESS:'Réussie', DENIED:'Refusée', FAILED:'Échec', IGNORED:'Ignorée',
  };
  protected readonly statuses: ReadonlyArray<{key:DeliveryKey; label:string}> = [
    {key:'accepted',label:'Acceptées'},
    {key:'pending',label:'En attente'},
    {key:'retry_pending',label:'À réessayer'},
    {key:'failed',label:'Échecs'},
  ];

  constructor() {
    this.load(0);
    this.loadDeliveries();
  }

  protected apply() {
    this.applied = {
      action:this.draft.action.trim(), result:this.draft.result, correlation:this.draft.correlation.trim(),
    };
    this.load(0);
  }

  protected load(offset:number) {
    if (offset < 0 || this.loading()) return;
    let params = new HttpParams().set('limit',this.pageSize+1).set('offset',offset);
    if (this.applied.action) params = params.set('action',this.applied.action);
    if (this.applied.result) params = params.set('result',this.applied.result);
    if (this.applied.correlation) params = params.set('correlation_id',this.applied.correlation);
    this.loading.set(true);
    this.error.set('');
    this.http.get<AuditEntry[]>('/api/v1/admin/audit',{params})
      .pipe(takeUntilDestroyed(this.destroy),finalize(()=>this.loading.set(false)))
      .subscribe({
        next: rows=> {this.rows.set(rows); this.offset.set(offset);},
        error: error=>this.error.set(errorMessage(error,'Impossible de consulter le journal.')),
      });
  }

  protected loadDeliveries() {
    if (this.loadingDeliveries()) return;
    this.loadingDeliveries.set(true);
    this.deliveryError.set('');
    this.http.get<DeliveryOverview>('/api/v1/admin/notifications',{params:{hours:this.hours}})
      .pipe(takeUntilDestroyed(this.destroy),finalize(()=>this.loadingDeliveries.set(false)))
      .subscribe({
        next: totals=>this.deliveries.set(totals),
        error: error=>this.deliveryError.set(errorMessage(error,'Impossible de lire les livraisons.')),
      });
  }

  protected severity(result:string): 'success'|'danger'|'secondary' {
    return result==='SUCCESS'?'success':['FAILED','DENIED'].includes(result)?'danger':'secondary';
  }
}
