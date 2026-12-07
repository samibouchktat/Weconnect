import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';

import { type CommandDefinition } from '../profiles/profile-types';

export interface ProfileChoice {
  id: string;
  name: string;
  version: number;
  visibility: 'PUBLIC' | 'PRIVATE';
  archived_at: string | null;
  telemetry: readonly unknown[];
  commands: readonly CommandDefinition[];
}

@Injectable({providedIn: 'root'})
export class ProfileChoices {
  private readonly http = inject(HttpClient);

  list(query: string) {
    return this.http.get<ProfileChoice[]>('/api/v1/device-profiles', {
      params: new HttpParams().set('q', query.trim()).set('limit', 100),
    });
  }

  get(id: string) {
    return this.http.get<ProfileChoice>('/api/v1/device-profiles/' + id);
  }
}
