import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { finalize } from 'rxjs';

import { Identity, errorMessage } from '../../core/identity';

@Component({
  imports: [ReactiveFormsModule, ButtonModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="content-shell">
      <header class="page-header"><div><h1>Mon compte</h1><p>Coordonnées et sécurité de votre accès.</p></div></header>
      @if (error()) { <p class="feedback error" role="alert">{{ error() }}</p> }
      @if (success()) { <p class="feedback success" role="status">{{ success() }}</p> }
      <div class="workspace-grid account-grid">
        <section class="form-card" aria-labelledby="profile-title">
          <h2 id="profile-title">Profil personnel</h2>
          <form class="field-stack" [formGroup]="profile" (ngSubmit)="saveProfile()">
            <div class="form-grid">
              <label class="field">Prénom <input formControlName="first_name" autocomplete="given-name" required></label>
              <label class="field">Nom <input formControlName="last_name" autocomplete="family-name" required></label>
            </div>
            <label class="field">Adresse e-mail <input type="email" formControlName="email" autocomplete="email" required></label>
            @if (profile.controls.email.value.toLowerCase() !== identity.account()?.email) {
              <label class="field">Confirmer avec votre mot de passe
                <input type="password" formControlName="current_password" autocomplete="current-password" required>
              </label>
              <p class="muted">La modification de l’adresse ferme vos sessions actives.</p>
            }
            <button pButton type="submit" [loading]="busy() === 'profile'" [disabled]="!!busy()">Enregistrer le profil</button>
          </form>
        </section>
        <section class="form-card" aria-labelledby="password-title">
          <h2 id="password-title">Mot de passe</h2>
          <form class="field-stack" [formGroup]="passwords" (ngSubmit)="savePassword()">
            <label class="field">Mot de passe actuel <input type="password" formControlName="current" autocomplete="current-password" required></label>
            <label class="field">Nouveau mot de passe <input type="password" formControlName="next" autocomplete="new-password" minlength="12" required></label>
            <label class="field">Confirmer le nouveau mot de passe <input type="password" formControlName="confirmation" autocomplete="new-password" required></label>
            <p class="muted">Au moins 12 caractères. Les sessions actives seront fermées.</p>
            <button pButton type="submit" [loading]="busy() === 'password'" [disabled]="!!busy()">Changer le mot de passe</button>
          </form>
        </section>
      </div>
    </div>
  `,
})
export class AccountPage {
  protected readonly identity = inject(Identity);
  private readonly router = inject(Router);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly busy = signal<'profile' | 'password' | null>(null);
  protected readonly error = signal('');
  protected readonly success = signal('');
  private readonly initial = this.identity.account();
  protected readonly profile = this.fb.group({
    first_name: [this.initial?.first_name ?? '', [Validators.required, Validators.maxLength(100)]],
    last_name: [this.initial?.last_name ?? '', [Validators.required, Validators.maxLength(100)]],
    email: [this.initial?.email ?? '', [Validators.required, Validators.email]],
    current_password: [''],
  });
  protected readonly passwords = this.fb.group({
    current: ['', Validators.required],
    next: ['', [Validators.required, Validators.minLength(12), Validators.maxLength(128)]],
    confirmation: ['', Validators.required],
  });

  protected saveProfile(): void {
    const { first_name, last_name, email, current_password } = this.profile.getRawValue();
    const emailChanged = email.trim().toLowerCase() !== this.identity.account()?.email;
    this.success.set('');
    if (this.profile.invalid || (emailChanged && !current_password)) {
      this.error.set('Renseignez les coordonnées et confirmez toute modification de l’adresse e-mail.');
      return;
    }
    this.error.set('');
    this.busy.set('profile');
    this.identity.updateProfile({ first_name, last_name, ...(emailChanged ? { email, current_password } : {}) })
      .pipe(finalize(() => this.busy.set(null))).subscribe({
        next: () => {
          this.profile.controls.current_password.reset();
          if (emailChanged) void this.router.navigateByUrl('/connexion');
          else this.success.set('Profil enregistré.');
        },
        error: error => this.error.set(errorMessage(error, 'Impossible d’enregistrer le profil.')),
      });
  }

  protected savePassword(): void {
    const { current, next, confirmation } = this.passwords.getRawValue();
    this.success.set('');
    if (this.passwords.invalid || next !== confirmation) {
      this.error.set('Le nouveau mot de passe doit contenir au moins 12 caractères et correspondre à sa confirmation.');
      return;
    }
    this.error.set('');
    this.busy.set('password');
    this.identity.updatePassword(current, next).pipe(finalize(() => this.busy.set(null))).subscribe({
      next: () => void this.router.navigateByUrl('/connexion'),
      error: error => this.error.set(errorMessage(error, 'Impossible de changer le mot de passe.')),
    });
  }
}
