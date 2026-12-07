import { HttpClient, HttpParams } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { finalize } from 'rxjs';

import { type Account, type AccountStatus, errorMessage } from '../../core/identity';

const USERS = '/api/v1/users';
const PAGE_SIZE = 25;
type Editor = 'create' | Account | null;

@Component({
  imports: [ButtonModule, ReactiveFormsModule, TagModule],
  templateUrl: './clients-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ClientsPage {
  private readonly http = inject(HttpClient);
  private readonly fb = inject(NonNullableFormBuilder);

  protected readonly clients = signal<Account[]>([]);
  protected readonly editor = signal<Editor>(null);
  protected readonly page = signal(0);
  protected readonly loading = signal(false);
  protected readonly saving = signal(false);
  protected readonly error = signal('');
  protected readonly editError = signal('');
  protected readonly success = signal('');
  protected readonly query = this.fb.control('', Validators.maxLength(100));

  protected readonly form = this.fb.group({
    first_name: ['', [Validators.required, Validators.maxLength(100)]],
    last_name: ['', [Validators.required, Validators.maxLength(100)]],
    email: ['', [Validators.required, Validators.email]],
    password: [''],
    email_verified: [false],
    status: this.fb.control<AccountStatus>('ACTIVE'),
  });

  constructor() {
    this.form.controls.email.valueChanges.pipe(takeUntilDestroyed()).subscribe(()=>{
      this.form.controls.email_verified.setValue(false);
    });
    this.load(0);
  }

  protected load(page: number): void {
    if (this.query.invalid || page < 0) return;
    this.error.set('');
    this.loading.set(true);
    const params = new HttpParams()
      .set('q', this.query.value.trim())
      .set('offset', page * PAGE_SIZE)
      .set('limit', PAGE_SIZE + 1);
    this.http.get<Account[]>(USERS, { params }).pipe(finalize(() => this.loading.set(false))).subscribe({
      next: clients => { this.page.set(page); this.clients.set(clients); },
      error: error => this.error.set(errorMessage(error, 'Impossible de charger les comptes clients.')),
    });
  }

  protected displayedClients(): Account[] { return this.clients().slice(0, PAGE_SIZE); }
  protected hasNext(): boolean { return this.clients().length > PAGE_SIZE; }

  protected open(editor: Editor): void {
    this.editError.set('');
    this.success.set('');
    this.editor.set(editor);
    if (typeof editor === 'object' && editor) this.form.reset({ ...editor, password: '' }, {emitEvent:false});
    else this.form.reset({ status: 'ACTIVE', email_verified:false }, {emitEvent:false});
  }

  protected save(): void {
    const editor = this.editor();
    if (!editor) return;
    const { first_name, last_name, email, password, status, email_verified } = this.form.getRawValue();
    if (this.form.invalid || (editor === 'create' && password.length < 12)) {
      this.editError.set('Renseignez les coordonnées et, pour un nouveau compte, un mot de passe d’au moins 12 caractères.');
      return;
    }

    const names = { first_name, last_name, email, email_verified };
    const request = editor === 'create'
      ? this.http.post<Account>(USERS, { ...names, password })
      : this.http.patch<Account>(USERS + '/' + editor.id, { ...names, status });
    this.editError.set('');
    this.saving.set(true);
    request.pipe(finalize(() => this.saving.set(false))).subscribe({
      next: () => {
        this.open(null);
        this.success.set(editor === 'create' ? 'Compte client créé.' : 'Compte client modifié.');
        this.load(0);
      },
      error: error => this.editError.set(errorMessage(error, 'Impossible d’enregistrer le compte.')),
    });
  }
}
