import { HttpClient, HttpParams } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { finalize } from 'rxjs';

import { Identity, errorMessage } from '../../core/identity';
import { ProfileEditor } from './profile-editor';
import { PROFILES, type Profile, type ProfileEdit } from './profile-types';

const PAGE_SIZE = 25;

@Component({
  imports: [ButtonModule, ProfileEditor, ReactiveFormsModule, TagModule],
  templateUrl: './profiles-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ProfilesPage {
  private readonly http = inject(HttpClient);
  private readonly identity = inject(Identity);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly profiles = signal<Profile[]>([]);
  protected readonly selected = signal<Profile | null>(null);
  protected readonly editor = signal<ProfileEdit | null>(null);
  protected readonly archiveTarget = signal<Profile | null>(null);
  protected readonly loading = signal(false);
  protected readonly archiving = signal(false);
  protected readonly page = signal(0);
  protected readonly error = signal('');
  protected readonly success = signal('');
  protected readonly filters = this.fb.group({ query: '', archived: false });

  constructor() { this.load(0); }

  protected load(page: number): void {
    if (page < 0) return;
    this.loading.set(true);
    this.error.set('');
    const { query, archived } = this.filters.getRawValue();
    const params = new HttpParams()
      .set('q', query.trim())
      .set('offset', page * PAGE_SIZE)
      .set('limit', PAGE_SIZE + 1)
      .set('include_archived', archived);
    this.http.get<Profile[]>(PROFILES, { params }).pipe(finalize(() => this.loading.set(false))).subscribe({
      next: profiles => { this.page.set(page); this.profiles.set(profiles); },
      error: error => this.error.set(errorMessage(error, 'Impossible de charger le catalogue des profils.')),
    });
  }

  protected displayedProfiles(): Profile[] { return this.profiles().slice(0, PAGE_SIZE); }
  protected hasNext(): boolean { return this.profiles().length > PAGE_SIZE; }

  protected canEdit(profile: Profile): boolean {
    const actor = this.identity.account();
    if (!actor || profile.archived_at) return false;
    return actor.role === 'ADMIN' ? profile.visibility === 'PUBLIC' : profile.owner_id === actor.id;
  }

  protected showEditor(edit: ProfileEdit): void {
    this.success.set('');
    this.archiveTarget.set(null);
    this.editor.set(edit);
  }

  protected revisionSaved(profile: Profile): void {
    this.editor.set(null);
    this.selected.set(profile);
    this.success.set('Profil enregistré.');
    this.load(0);
  }

  protected archive(): void {
    const target = this.archiveTarget();
    if (!target || this.archiving()) return;
    this.archiving.set(true);
    this.error.set('');
    this.http.delete<void>(PROFILES + '/' + target.id).pipe(finalize(() => this.archiving.set(false))).subscribe({
      next: () => {
        this.archiveTarget.set(null);
        this.selected.set(null);
        this.success.set('Cette version a été archivée.');
        this.load(0);
      },
      error: error => this.error.set(errorMessage(error, 'Impossible d’archiver cette version.')),
    });
  }
}
