import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { Subject, catchError, finalize, map, of, switchMap } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { DeviceApi, type DeviceStatus, type DeviceSummary, STATE_OPTIONS, STATUS_LABELS } from './device-api';

@Component({
  imports: [ButtonModule, DatePipe, ReactiveFormsModule, RouterLink, TagModule],
  templateUrl: './device-list.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeviceList {
  private readonly api = inject(DeviceApi);
  protected readonly admin = inject(ActivatedRoute).snapshot.data['admin'] === true;
  protected readonly states = STATE_OPTIONS;
  protected readonly labels = STATUS_LABELS;
  protected readonly items = signal<DeviceSummary[]>([]);
  protected readonly counts = signal<Partial<Record<DeviceStatus, number>>>({});
  protected readonly total = signal(0);
  protected readonly page = signal(0);
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  protected readonly perPage = 20;
  protected readonly pages = computed(() => Math.max(1, Math.ceil(this.total() / this.perPage)));
  protected readonly filters = inject(NonNullableFormBuilder).group({
    q: '', status: '', protocol_id: '', include_archived: false,
  });
  private readonly reload = new Subject<number>();
  protected readonly protocols = signal<{id: string; name: string}[]>([]);

  constructor() {
    this.reload.pipe(
      switchMap(page => {
        this.loading.set(true);
        this.error.set('');
        return this.api.list(this.admin, this.filters.getRawValue(), page * this.perPage, this.perPage).pipe(
          map(result => ({result, page})),
          catchError(error => {
            this.error.set(errorMessage(error, 'Impossible de charger les équipements.'));
            return of(null);
          }),
          finalize(() => this.loading.set(false)),
        );
      }),
      takeUntilDestroyed(),
    ).subscribe(snapshot => {
      if (snapshot) {
        this.items.set(snapshot.result.items);
        this.total.set(snapshot.result.total);
        this.counts.set(snapshot.result.statuses);
        this.page.set(snapshot.page);
      }
    });
    this.api.protocols(this.admin).pipe(takeUntilDestroyed()).subscribe({
      next: protocols => this.protocols.set(protocols),
      error: () => this.protocols.set([]),
    });
    this.load(0);
  }

  protected load(page: number): void { this.reload.next(Math.max(0, page)); }
}
