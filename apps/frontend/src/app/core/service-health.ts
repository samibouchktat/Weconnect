import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, map, of, timeout } from 'rxjs';

type Check = 'up' | 'down';
type ServiceStatus = Check | 'unreachable';

export interface MonitoredService {
  readonly id: string;
  readonly name: string;
  readonly description: string;
  readonly icon: string;
}

export interface ServiceHealth {
  readonly service: MonitoredService;
  readonly status: ServiceStatus;
  readonly checks: Readonly<Record<string, Check>>;
}

export const SERVICES: readonly MonitoredService[] = [
  {
    id: 'core-api', name: 'Core API', icon: 'pi-server',
    description: 'Cœur de la plateforme',
  },
  {
    id: 'core-worker', name: 'Core Worker', icon: 'pi-cog',
    description: 'Processus de traitement en arrière-plan',
  },
  {
    id: 'protocol-gateway', name: 'Protocol Gateway', icon: 'pi-sitemap',
    description: 'Passerelle indépendante pour les protocoles IoT',
  },
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isCheck(value: unknown): value is Check {
  return value === 'up' || value === 'down';
}

function readHealth(service: MonitoredService, body: unknown): ServiceHealth {
  if (isRecord(body)) {
    const status = body['status'];
    const checks = body['checks'];
    if ((isCheck(status) || status === 'unreachable')
        && isRecord(checks) && Object.values(checks).every(isCheck)) {
      return { service, status, checks: checks as Record<string, Check> };
    }
  }
  return { service, status: 'unreachable', checks: {} };
}

@Injectable({ providedIn: 'root' })
export class ServiceHealthClient {
  private readonly http = inject(HttpClient);

  checkAll(): Observable<ServiceHealth[]> {
    return this.http.get<unknown>('/api/v1/admin/health').pipe(
      timeout(6500),
      map(body => {
        const reports = Array.isArray(body) ? body.filter(isRecord) : [];
        return SERVICES.map(service =>
          readHealth(service, reports.find(report => report['service'] === service.id))
        );
      }),
      catchError(() => of(SERVICES.map(service => readHealth(service, null)))),
    );
  }

  downloadOpenApi(): Observable<Blob> {
    return this.http.get('/api/v1/openapi.json', { responseType: 'blob' });
  }
}
