import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, forkJoin, map, of, timeout } from 'rxjs';

type Check = 'up' | 'down';

export interface MonitoredService {
  readonly id: string;
  readonly name: string;
  readonly description: string;
  readonly icon: string;
  readonly endpoint: string;
}

export interface ServiceHealth {
  readonly service: MonitoredService;
  readonly status: Check | 'unreachable';
  readonly checks: Readonly<Record<string, Check>>;
}

export const SERVICES: readonly MonitoredService[] = [
  {
    id: 'core-api', name: 'Core API', icon: 'pi-server',
    description: 'Cœur de la plateforme',
    endpoint: '/health/ready',
  },
  {
    id: 'core-worker', name: 'Core Worker', icon: 'pi-cog',
    description: 'Processus de traitement en arrière-plan',
    endpoint: '/health/worker/ready',
  },
  {
    id: 'protocol-gateway', name: 'Protocol Gateway', icon: 'pi-sitemap',
    description: 'Passerelle indépendante pour les protocoles IoT',
    endpoint: '/health/gateway/ready',
  },
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isCheck(value: unknown): value is Check {
  return value === 'up' || value === 'down';
}

function readHealth(service: MonitoredService, body: unknown, status: Check): ServiceHealth {
  if (isRecord(body) && body['service'] === service.id && body['status'] === status
      && isRecord(body['checks']) && Object.values(body['checks']).every(isCheck)) {
    return { service, status, checks: body['checks'] as Record<string, Check> };
  }
  return { service, status: 'unreachable', checks: {} };
}

@Injectable({ providedIn: 'root' })
export class ServiceHealthClient {
  private readonly http = inject(HttpClient);

  checkAll(): Observable<ServiceHealth[]> {
    return forkJoin(SERVICES.map(service => this.http.get<unknown>(service.endpoint).pipe(
      timeout(5000),
      map(body => readHealth(service, body, 'up')),
      catchError((error: unknown) => of(
        error instanceof HttpErrorResponse && error.status === 503
          ? readHealth(service, error.error, 'down')
          : { service, status: 'unreachable' as const, checks: {} },
      )),
    )));
  }
}
