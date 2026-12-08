import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { finalize } from 'rxjs';

import { Identity, errorMessage } from '../../core/identity';

@Component({
  imports: [ReactiveFormsModule, ButtonModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './login-page.css',
  template: `
    <section class="form-card login-card" aria-labelledby="login-title">
      <h1 id="login-title">Connexion</h1>
      <p class="muted">Accédez à votre espace WEConnect.</p>

      <form [formGroup]="form" (ngSubmit)="submit()" class="field-stack">
        <label class="field">Adresse e-mail
          <input type="email" name="email" autocomplete="username" formControlName="email" required>
        </label>
        <label class="field">Mot de passe
          <input type="password" name="password" autocomplete="current-password" formControlName="password" required>
        </label>
        @if (error()) { <p class="feedback error" role="alert">{{ error() }}</p> }
        <button pButton type="submit" [loading]="loading()">
          <i class="pi pi-sign-in" pButtonIcon aria-hidden="true"></i>
          <span pButtonLabel>Se connecter</span>
        </button>
      </form>
    </section>
  `,
})
export class LoginPage {
  private readonly identity = inject(Identity);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  protected readonly form = this.fb.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.maxLength(128)]],
  });

  protected submit(): void {
    if (this.form.invalid) {
      this.error.set('Saisissez une adresse e-mail valide et votre mot de passe.');
      return;
    }
    const { email, password } = this.form.getRawValue();
    this.error.set('');
    this.loading.set(true);
    this.identity.signIn(email.trim(), password).pipe(finalize(() => this.loading.set(false))).subscribe({
      next: () => {
        const requested = this.route.snapshot.queryParamMap.get('retour');
        const target = requested && /^\/(espace|clients|profils|mon-compte|equipements|tableaux|regles|notifications|protocoles|administration\/(?:supervision|equipements|protocoles|tableaux|regles|audit))(?:[/?#]|$)/.test(requested)
          ? requested : '/espace';
        void this.router.navigateByUrl(target);
      },
      error: error => this.error.set(errorMessage(error, 'La connexion est temporairement indisponible.')),
    });
  }
}
