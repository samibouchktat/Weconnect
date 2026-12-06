import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';

export type DeviceStatus = 'PENDING' | 'ONLINE' | 'OFFLINE' | 'DISABLED';
export type Scalar = string | number | boolean;
export type Config = Record<string, Scalar>;

export const STATUS_LABELS: Record<DeviceStatus, string> = {
  PENDING: 'En attente',
  ONLINE: 'En ligne',
  OFFLINE: 'Hors ligne',
  DISABLED: 'Désactivé',
};

export const STATE_OPTIONS = Object.entries(STATUS_LABELS) as [DeviceStatus, string][];

export interface FieldDefinition {
  type: 'string' | 'integer' | 'number' | 'boolean';
  title?: string;
  description?: string;
  default?: Scalar;
  enum?: Scalar[];
  minimum?: number;
  maximum?: number;
  minLength?: number;
  maxLength?: number;
}

export interface Protocol {
  id: string;
  name: string;
  version: string | null;
  configuration_schema: { properties?: Record<string, FieldDefinition>; required?: string[] };
  capabilities: string[];
  enabled: boolean;
  installed: boolean | null;
  available: boolean;
  configuration_supported: boolean;
}

export interface DeviceSummary {
  id: string;
  name: string;
  owner_id: string;
  profile_id: string;
  protocol_id: string;
  status: DeviceStatus;
  last_seen_at: string | null;
  connection_timeout: number;
  archived_at: string | null;
}

export interface Device extends DeviceSummary {
  description: string;
  protocol_config: Config;
  location: {lat: number; lon: number} | null;
}

export interface DeviceDraft {
  name: string;
  description: string;
  profile_id: string;
  protocol_id: string;
  protocol_config: Config;
  connection_timeout: number;
  location: {lat: number; lon: number} | null;
}

export interface DeviceCredential {
  identifier: string;
  secret: string;
  kind: string;
  expires_at: string | null;
  usable: boolean;
}

interface DevicePage {
  items: DeviceSummary[];
  total: number;
  statuses: Record<DeviceStatus, number>;
}

const API = '/api/v1';
const DEVICES = API + '/devices';

@Injectable({providedIn: 'root'})
export class DeviceApi {
  private readonly http = inject(HttpClient);

  list(admin: boolean, filters: {q: string; status: string; protocol_id: string; include_archived: boolean},
       offset: number, limit: number) {
    const path = admin ? API + '/admin/devices' : DEVICES;
    let params = new HttpParams({fromObject: {
      q: filters.q, include_archived: filters.include_archived, offset, limit,
    }});
    if (filters.status) params = params.set('status', filters.status);
    if (filters.protocol_id) params = params.set('protocol_id', filters.protocol_id);
    return this.http.get<DevicePage>(path, {params});
  }

  get(id: string) { return this.http.get<Device>(DEVICES + '/' + id); }
  create(draft: DeviceDraft) {
    return this.http.post<{device: Device; credential: DeviceCredential}>(DEVICES, draft);
  }
  patch(id: string, update: Partial<DeviceDraft> & {enabled?: boolean}) {
    return this.http.patch<Device>(DEVICES + '/' + id, update);
  }
  archive(id: string) { return this.http.delete<void>(DEVICES + '/' + id); }
  rotate(id: string) { return this.http.post<DeviceCredential>(DEVICES + '/' + id + '/credentials/rotate', null); }
  protocols(admin = false) {
    return this.http.get<Protocol[]>(API + (admin ? '/admin/protocols' : '/protocols'));
  }
  setEnabled(id: string, enabled: boolean) {
    return this.http.patch<Protocol>(API + '/admin/protocols/' + id + '/status', {enabled});
  }
  synchronize() {
    return this.http.post<Protocol[]>(API + '/admin/protocols/synchronize', null);
  }
}
