import { DatePipe, KeyValuePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { Subject, exhaustMap, finalize, merge, timer } from 'rxjs';

import { SERVICES, ServiceHealth, ServiceHealthClient } from '../../core/service-health';

@Component({
  imports: [ButtonModule, DatePipe, KeyValuePipe, TagModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './status-page.html',
})
export class StatusPage {
  private readonly health = inject(ServiceHealthClient);
  private readonly refresh = new Subject<void>();

  protected readonly services = SERVICES;
  protected readonly report = signal<readonly ServiceHealth[]>([]);
  protected readonly checkedAt = signal<Date | null>(null);
  protected readonly loading = signal(false);
  protected readonly available = computed(() => this.report().filter(item => item.status === 'up').length);
  protected readonly summary = computed(() => {
    if (!this.checkedAt()) return 'Vérification des services en cours';
    if (this.available() === this.services.length) return 'Tous les services répondent';
    return 'Certains services nécessitent une vérification';
  });

  protected readonly names: Readonly<Partial<Record<string, string>>> = {
    postgresql: 'PostgreSQL',
    redis: 'Redis',
  };

  protected readonly statusLabels = {
    up: { label: 'Disponible', tone: 'success' },
    down: { label: 'Dégradé', tone: 'warn' },
    unreachable: { label: 'Injoignable', tone: 'danger' },
  } as const;

  constructor() {
    merge(timer(0, 30000), this.refresh).pipe(
      exhaustMap(() => {
        this.loading.set(true);
        return this.health.checkAll().pipe(finalize(() => this.loading.set(false)));
      }),
      takeUntilDestroyed(),
    ).subscribe(report => {
      this.report.set(report);
      this.checkedAt.set(new Date());
    });
  }

  protected refreshNow(): void {
    this.refresh.next();
  }
}
