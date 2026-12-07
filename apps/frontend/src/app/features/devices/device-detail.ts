import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, effect, inject, signal } from '@angular/core';
import { FormControl, FormRecord, NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { finalize, forkJoin, of, switchMap } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { CredentialPanel } from './credential-panel';
import { DeviceTelemetry } from './device-telemetry';
import { DeviceCommands } from './device-commands';
import { DeviceApi, type Device, type DeviceCredential, type DeviceDraft, type Protocol, type Scalar, STATUS_LABELS } from './device-api';
import { type ProfileChoice, ProfileChoices } from './profile-choices';
import { ProtocolConfiguration, configurationForm, configurationValues } from './protocol-configuration';

@Component({
  imports: [DatePipe, RouterLink, ButtonModule, TagModule, ReactiveFormsModule, CredentialPanel, ProtocolConfiguration, DeviceTelemetry, DeviceCommands],
  templateUrl: './device-detail.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeviceDetail {
  private readonly api = inject(DeviceApi);
  private readonly profileApi = inject(ProfileChoices);
  private readonly route = inject(ActivatedRoute);
  private readonly fb = inject(NonNullableFormBuilder);
  protected readonly labels = STATUS_LABELS;
  protected readonly device = signal<Device | null>(null);
  protected readonly profile = signal<ProfileChoice | null>(null);
  protected readonly proposal = signal<Protocol | null>(null);
  protected readonly protocols = signal<Protocol[]>([]);
  protected readonly profiles = signal<ProfileChoice[]>([]);
  protected readonly profileQuery = this.fb.control('');
  protected readonly credential = signal<DeviceCredential | null>(null);
  protected readonly commandRevision = signal(0);
  protected readonly editing = signal(false);
  protected readonly loading = signal(true);
  protected readonly busy = signal(false);
  protected readonly confirm = signal<'archive' | 'rotate' | null>(null);
  protected readonly error = signal('');
  protected readonly feedback = signal('');
  protected readonly configuration = signal(new FormRecord<FormControl<Scalar | null>>({}));
  protected readonly fields = this.fb.group({
    name: ['', [Validators.required, Validators.maxLength(120)]],
    description: ['', Validators.maxLength(2000)],
    profile_id: ['', Validators.required],
    protocol_id: ['', Validators.required],
    connection_timeout: [60, [Validators.required, Validators.min(10), Validators.max(86400)]],
    lat: new FormControl<number | null>(null, [Validators.min(-90), Validators.max(90)]),
    lon: new FormControl<number | null>(null, [Validators.min(-180), Validators.max(180)]),
    enabled: true,
    confirm_protocol_change: false,
  });

  constructor() {
    this.load();
    effect(onCleanup => {
      const current = this.device();
      if (current?.status !== 'ONLINE') return;
      const check = window.setInterval(() => this.refreshConnection(), 3000);
      onCleanup(() => window.clearInterval(check));
    });
  }

  private load(): void {
    const id = this.route.snapshot.paramMap.get('id') ?? '';
    this.loading.set(true);
    this.api.get(id).pipe(
      switchMap(device => forkJoin({
        device: of(device),
        profile: this.profileApi.get(device.profile_id),
        protocols: this.api.protocols(),
      })),
      finalize(() => this.loading.set(false)),
    ).subscribe({
      next: ({device, profile, protocols}) => {
        this.device.set(device);
        this.profile.set(profile);
        this.protocols.set(protocols);
      },
      error: error => this.error.set(errorMessage(error, 'Impossible de charger cet équipement.')),
    });
  }

  protected refreshCommands(): void { this.commandRevision.update(value => value + 1); }

  protected acceptsCommands(device: Device): boolean {
    return !device.archived_at && device.status !== 'DISABLED'
      && !!this.protocols().find(protocol => protocol.id === device.protocol_id && protocol.enabled
        && protocol.capabilities.includes('commands'));
  }

  protected refreshConnection(): void {
    const current = this.device();
    if (!current) return;
    this.api.get(current.id).subscribe({
      next: updated => this.device.update(item =>
        item?.id === updated.id &&
        (item.status !== updated.status || item.last_seen_at !== updated.last_seen_at)
          ? {...item, status: updated.status, last_seen_at: updated.last_seen_at}
          : item
      ),
      error: () => {},
    });
  }

  protected edit(): void {
    const device = this.device();
    if (!device || device.archived_at) return;
    this.error.set('');
    this.feedback.set('');
    this.confirm.set(null);
    this.editing.set(true);
    this.fields.reset({
      ...device, enabled: device.status !== 'DISABLED', confirm_protocol_change: false,
      lat: device.location?.lat ?? null, lon: device.location?.lon ?? null,
    });
    this.pickProtocol(device.protocol_id);
    this.loadProfiles();
  }

  protected loadProfiles(): void {
    this.profileApi.list(this.profileQuery.value).subscribe({
      next: profiles => this.profiles.set(profiles.filter(profile => profile.id !== this.profile()?.id || !this.profile()?.archived_at)),
      error: error => this.error.set(errorMessage(error, 'Impossible de charger les profils.')),
    });
  }

  protected pickProtocol(id: string): void {
    const original = this.device();
    const protocol = this.protocols().find(item => item.id === id) ?? null;
    this.proposal.set(protocol);
    if (protocol) this.configuration.set(configurationForm(protocol, original?.protocol_id === id ? original.protocol_config : {}));
    this.fields.controls.confirm_protocol_change.reset(false);
  }

  protected save(): void {
    const device = this.device();
    if (!device || this.busy()) return;
    const value = this.fields.getRawValue();
    const protocolChanged = value.protocol_id !== device.protocol_id;
    const profileChanged = value.profile_id !== device.profile_id;
    const enabled = device.status !== 'DISABLED';
    const {lat, lon} = value;
    const config = configurationValues(this.configuration());
    const original = device.protocol_config;
    const configChanged = Object.keys(config).length !== Object.keys(original).length
      || Object.entries(config).some(([key, value]) => original[key] !== value);
    if (this.fields.invalid || !value.name.trim() || !Number.isInteger(value.connection_timeout)
        || (lat === null) !== (lon === null) || (protocolChanged && !value.confirm_protocol_change)
        || ((protocolChanged || configChanged) && this.configuration().invalid)) {
      this.configuration().markAllAsTouched();
      this.error.set('Vérifiez les champs et confirmez tout changement de protocole.');
      return;
    }

    const body: Partial<DeviceDraft> & {enabled?: boolean} = {};
    if (value.name !== device.name) body.name = value.name;
    if (value.description !== device.description) body.description = value.description;
    if (value.connection_timeout !== device.connection_timeout) body.connection_timeout = value.connection_timeout;
    if (value.enabled !== enabled) body.enabled = value.enabled;
    if (profileChanged) body.profile_id = value.profile_id;
    if (protocolChanged) body.protocol_id = value.protocol_id;
    if (configChanged || protocolChanged) body.protocol_config = config;
    if (lat !== (device.location?.lat ?? null) || lon !== (device.location?.lon ?? null)) {
      body.location = lat !== null && lon !== null ? {lat, lon} : null;
    }
    this.error.set('');
    this.busy.set(true);
    this.api.patch(device.id, body).pipe(finalize(() => this.busy.set(false))).subscribe({
      next: updated => {
        this.device.set(updated);
        this.editing.set(false);
        if (protocolChanged) this.credential.set(null);
        this.feedback.set(protocolChanged
          ? 'Protocole modifié. Générez un nouvel identifiant avant la prochaine connexion.'
          : 'Équipement modifié.');
        if (profileChanged) this.profileApi.get(updated.profile_id).subscribe(profile => this.profile.set(profile));
      },
      error: error => this.error.set(errorMessage(error, 'Impossible de modifier l’équipement.')),
    });
  }

  protected perform(): void {
    const device = this.device();
    const action = this.confirm();
    if (!device || this.busy() || !action) return;
    this.busy.set(true);
    this.error.set('');
    this.feedback.set('');
    const finish = () => this.busy.set(false);
    if (action === 'rotate') {
      this.api.rotate(device.id).pipe(finalize(finish)).subscribe({
        next: credential => {
          this.confirm.set(null);
          this.credential.set(credential);
          this.feedback.set('Nouvel identifiant généré. L’ancien identifiant est révoqué.');
        },
        error: error => this.error.set(errorMessage(error, 'Impossible de générer un nouvel identifiant.')),
      });
    } else {
      this.api.archive(device.id).pipe(finalize(finish)).subscribe({
        next: () => {
          this.confirm.set(null);
          this.credential.set(null);
          this.feedback.set('Équipement archivé et identifiants révoqués.');
          this.load();
        },
        error: error => this.error.set(errorMessage(error, 'Impossible d’archiver cet équipement.')),
      });
    }
  }
}
