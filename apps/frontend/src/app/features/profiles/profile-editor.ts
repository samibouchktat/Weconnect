import { NgTemplateOutlet } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, inject, input, output, signal } from '@angular/core';
import { FormControl, NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { finalize } from 'rxjs';

import { Identity, errorMessage } from '../../core/identity';
import {
  DATA_TYPES, PROFILES, type CommandDefinition, type CommandParameter, type DataType,
  type Profile, type ProfileEdit, type ProfileRevision, type TelemetryDefinition, type TypedValue,
} from './profile-types';

function valueForm(fb: NonNullableFormBuilder, source?: TelemetryDefinition | CommandParameter) {
  const constraints = source?.constraints ?? {};
  return fb.group({
    key: [source?.key ?? '', [Validators.required, Validators.pattern('^[a-z][a-z0-9_]{0,63}$')]],
    label: [source?.label ?? '', [Validators.required, Validators.maxLength(120)]],
    data_type: fb.control<DataType>(source?.data_type ?? 'NUMBER'),
    unit: [source && 'unit' in source ? source.unit ?? '' : '', Validators.maxLength(30)],
    required: [source && 'required' in source ? source.required : true],
    minimum: new FormControl<number | null>(constraints.minimum ?? null),
    maximum: new FormControl<number | null>(constraints.maximum ?? null),
    min_length: new FormControl<number | null>(constraints.min_length ?? null),
    max_length: new FormControl<number | null>(constraints.max_length ?? null),
    choices: [constraints.choices?.join('\n') ?? ''],
  });
}

type ValueForm = ReturnType<typeof valueForm>;

function commandForm(fb: NonNullableFormBuilder, source?: CommandDefinition) {
  return fb.group({
    key: [source?.key ?? '', [Validators.required, Validators.pattern('^[a-z][a-z0-9_]{0,63}$')]],
    label: [source?.label ?? '', [Validators.required, Validators.maxLength(120)]],
    description: [source?.description ?? '', Validators.maxLength(1000)],
    parameters: fb.array((source?.parameters ?? []).map(parameter => valueForm(fb, parameter))),
  });
}

function typedValue(value: ReturnType<ValueForm['getRawValue']>): TypedValue {
  const { key, label, data_type, minimum, maximum, min_length, max_length, choices } = value;
  const numeric = data_type === 'NUMBER' || data_type === 'INTEGER';
  return {
    key, label, data_type,
    constraints: numeric ? { minimum, maximum } : data_type === 'STRING'
      ? { min_length, max_length, choices: choices.split('\n').map(choice => choice.trim()).filter(Boolean) } : {},
  };
}

@Component({
  selector: 'wc-profile-editor',
  imports: [ButtonModule, NgTemplateOutlet, ReactiveFormsModule],
  templateUrl: './profile-editor.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ProfileEditor implements OnInit {
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly http = inject(HttpClient);
  private readonly identity = inject(Identity);
  readonly selection = input.required<ProfileEdit>();
  readonly saved = output<Profile>();
  readonly cancelled = output<void>();

  protected readonly types = DATA_TYPES;
  protected readonly error = signal('');
  protected readonly saving = signal(false);
  protected readonly form = this.fb.group({
    name: ['', [Validators.required, Validators.maxLength(120)]],
    description: ['', Validators.maxLength(2000)],
    telemetry: this.fb.array<ValueForm>([]),
    commands: this.fb.array<ReturnType<typeof commandForm>>([]),
  });

  ngOnInit(): void {
    const edit = this.selection();
    if (edit.mode === 'create') return;
    const { name, description, telemetry, commands } = edit.profile;
    this.form.patchValue({ name, description });
    if (edit.mode === 'version') {
      for (const definition of telemetry) this.form.controls.telemetry.push(valueForm(this.fb, definition));
      for (const command of commands) this.form.controls.commands.push(commandForm(this.fb, command));
    }
  }

  protected addTelemetry(): void { this.form.controls.telemetry.push(valueForm(this.fb)); }
  protected addCommand(): void { this.form.controls.commands.push(commandForm(this.fb)); }
  protected addParameter(index: number): void {
    this.form.controls.commands.at(index).controls.parameters.push(valueForm(this.fb));
  }

  protected save(): void {
    if (this.saving()) return;
    const edit = this.selection();
    const { name, description, telemetry, commands } = this.form.getRawValue();
    if (this.form.invalid || (edit.mode !== 'metadata' && !telemetry.length && !commands.length)) {
      this.error.set('Renseignez le nom, les libellés et les clés. Ajoutez au moins une mesure ou une commande.');
      return;
    }

    const body: ProfileRevision = {
      name, description,
      telemetry: telemetry.map(value => ({ ...typedValue(value), unit: value.unit || null })),
      commands: commands.map(({ key, label, description: info, parameters }) => ({
        key, label, description: info,
        parameters: parameters.map(value => ({ ...typedValue(value), required: value.required })),
      })),
    };
    const request = edit.mode === 'create'
      ? this.http.post<Profile>(PROFILES, {
        ...body, visibility: this.identity.account()?.role === 'ADMIN' ? 'PUBLIC' : 'PRIVATE',
      })
      : edit.mode === 'metadata'
        ? this.http.patch<Profile>(PROFILES + '/' + edit.profile.id, { name, description })
        : this.http.post<Profile>(PROFILES + '/' + edit.profile.id + '/versions', body);
    this.error.set('');
    this.saving.set(true);
    request.pipe(finalize(() => this.saving.set(false))).subscribe({
      next: profile => this.saved.emit(profile),
      error: error => this.error.set(errorMessage(error, 'Impossible d’enregistrer le profil.')),
    });
  }
}
