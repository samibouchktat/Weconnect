import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormRecord, NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { finalize } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { CredentialPanel } from './credential-panel';
import { DeviceApi, type Device, type DeviceCredential, type Protocol, type Scalar } from './device-api';
import { type ProfileChoice, ProfileChoices } from './profile-choices';
import { ProtocolConfiguration, configurationForm, configurationValues } from './protocol-configuration';

@Component({
  imports: [ButtonModule, ReactiveFormsModule, RouterLink, CredentialPanel, ProtocolConfiguration],
  templateUrl: './device-wizard.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeviceWizard {
  private readonly api = inject(DeviceApi);
  private readonly profilesApi = inject(ProfileChoices);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly step = signal(1);
  protected readonly steps = ['Informations', 'Profil', 'Protocole', 'Configuration', 'Identifiants'];
  protected readonly form = this.fb.group({
    name: ['', [Validators.required, Validators.maxLength(120)]],
    description: ['', Validators.maxLength(2000)],
    connection_timeout: [60, [Validators.required, Validators.min(10), Validators.max(86400)]],
    lat: new FormControl<number | null>(null, [Validators.min(-90), Validators.max(90)]),
    lon: new FormControl<number | null>(null, [Validators.min(-180), Validators.max(180)]),
  });
  protected readonly profileQuery = this.fb.control('');
  protected readonly profiles = signal<ProfileChoice[]>([]);
  protected readonly profile = signal<ProfileChoice | null>(null);
  protected readonly protocols = signal<Protocol[]>([]);
  protected readonly protocol = signal<Protocol | null>(null);
  protected readonly configuration = signal(new FormRecord<FormControl<Scalar | null>>({}));
  protected readonly saving = signal(false);
  protected readonly loadingChoices = signal(false);
  protected readonly error = signal('');
  protected readonly registered = signal<{device: Device; credential: DeviceCredential} | null>(null);
  protected readonly compatible = computed(() => {
    const profile = this.profile();
    return this.protocols().filter(protocol => !profile ||
      ((!profile.telemetry.length || protocol.capabilities.includes('telemetry')) &&
       (!profile.commands.length || protocol.capabilities.includes('commands'))));
  });

  constructor() {
    this.loadProfiles();
    this.api.protocols().pipe(takeUntilDestroyed()).subscribe({
      next: protocols => this.protocols.set(protocols),
      error: error => this.error.set(errorMessage(error, 'Impossible de charger les protocoles.')),
    });
  }

  protected loadProfiles(): void {
    this.loadingChoices.set(true);
    this.profilesApi.list(this.profileQuery.value).pipe(finalize(() => this.loadingChoices.set(false))).subscribe({
      next: profiles => this.profiles.set(profiles),
      error: error => this.error.set(errorMessage(error, 'Impossible de charger les versions de profil.')),
    });
  }

  protected pickProfile(profile: ProfileChoice): void {
    if (this.profile()?.id !== profile.id) this.protocol.set(null);
    this.profile.set(profile);
  }

  protected pickProtocol(protocol: Protocol): void {
    if (!protocol.enabled || !protocol.configuration_supported) return;
    if (this.protocol()?.id !== protocol.id) this.configuration.set(configurationForm(protocol));
    this.protocol.set(protocol);
  }

  protected next(): void {
    this.error.set('');
    switch (this.step()) {
      case 1: {
        const values = this.form.getRawValue();
        if (this.form.invalid || !values.name.trim() || !Number.isInteger(values.connection_timeout)
            || (values.lat === null) !== (values.lon === null)) {
          this.error.set('Saisissez le nom, un délai entier et, si nécessaire, les deux coordonnées.');
          return;
        }
        break;
      }
      case 2:
        if (!this.profile()) { this.error.set('Choisissez une version de profil.'); return; }
        break;
      case 3:
        if (!this.protocol()) { this.error.set('Choisissez un protocole compatible et activé.'); return; }
        break;
      case 4:
        if (this.configuration().invalid) {
          this.configuration().markAllAsTouched();
          this.error.set('Complétez les paramètres de communication.');
          return;
        }
        break;
    }
    this.step.update(step => Math.min(5, step + 1));
  }

  protected previous(): void {
    this.error.set('');
    this.step.update(step => Math.max(1, step - 1));
  }

  protected save(): void {
    const profile = this.profile();
    const protocol = this.protocol();
    if (this.saving() || this.registered() || !profile || !protocol) return;
    const {name, description, connection_timeout, lat, lon} = this.form.getRawValue();
    this.saving.set(true);
    this.error.set('');
    this.api.create({
      name, description, connection_timeout, profile_id: profile.id, protocol_id: protocol.id,
      protocol_config: configurationValues(this.configuration()),
      location: lat !== null && lon !== null ? {lat, lon} : null,
    }).pipe(finalize(() => this.saving.set(false))).subscribe({
      next: result => this.registered.set(result),
      error: error => this.error.set(errorMessage(error, 'Impossible d’enregistrer cet équipement.')),
    });
  }
}
