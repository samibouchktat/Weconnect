import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { FormControl, FormRecord, ReactiveFormsModule, type ValidatorFn, Validators } from '@angular/forms';

import { type Config, type Protocol, type Scalar } from './device-api';

export function fieldDefinitions(protocol: Protocol) {
  return Object.entries(protocol.configuration_schema.properties ?? {});
}

export function configurationForm(protocol: Protocol, initial: Config = {}) {
  const required = protocol.configuration_schema.required ?? [];
  const fields = fieldDefinitions(protocol).map(([key, definition]) => {
    const bounds: ValidatorFn[] = [];
    if (definition.minimum !== undefined) bounds.push(Validators.min(definition.minimum));
    if (definition.maximum !== undefined) bounds.push(Validators.max(definition.maximum));
    if (definition.minLength !== undefined) bounds.push(Validators.minLength(definition.minLength));
    if (definition.maxLength !== undefined) bounds.push(Validators.maxLength(definition.maxLength));
    if (required.includes(key)) bounds.push(Validators.required);
    if (definition.type === 'integer') {
      bounds.push(control => control.value === null || Number.isInteger(control.value) ? null : {integer: true});
    }
    return [key, new FormControl<Scalar | null>(initial[key] ?? definition.default ?? null, bounds)];
  });
  return new FormRecord<FormControl<Scalar | null>>(Object.fromEntries(fields));
}

export function configurationValues(form: FormRecord<FormControl<Scalar | null>>): Config {
  const values = Object.entries(form.getRawValue()).filter(
    (entry): entry is [string, Scalar] => entry[1] !== null,
  );
  return Object.fromEntries(values);
}

@Component({
  selector: 'wc-protocol-configuration',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (!protocol().configuration_supported) {
      <p class="feedback error" role="alert">Ce schéma de configuration n’est pas pris en charge.</p>
    } @else {
      <div class="form-grid" [formGroup]="configuration()">
        @for (item of fields(protocol()); track item[0]) {
          @let key = item[0];
          @let definition = item[1];
          <label class="field">
            {{ definition.title || key }}
            @if (protocol().configuration_schema.required?.includes(key)) { <span class="sr-only">(obligatoire)</span> }
            @if (definition.enum; as choices) {
              <select [formControlName]="key" [attr.aria-label]="definition.title || key">
                <option [ngValue]="null">Choisir une valeur</option>
                @for (choice of choices; track $index) { <option [ngValue]="choice">{{ choice }}</option> }
              </select>
            } @else if (definition.type === 'boolean') {
              <select [formControlName]="key" [attr.aria-label]="definition.title || key">
                <option [ngValue]="null">Choisir une valeur</option>
                <option [ngValue]="true">Oui</option>
                <option [ngValue]="false">Non</option>
              </select>
            } @else if (definition.type === 'number' || definition.type === 'integer') {
              <input type="number" [formControlName]="key" [attr.step]="definition.type === 'integer' ? 1 : 'any'"
                     [attr.min]="definition.minimum ?? null" [attr.max]="definition.maximum ?? null">
            } @else {
              <input [formControlName]="key" [attr.maxlength]="definition.maxLength ?? 4096">
            }
            @if (definition.description) { <small class="muted">{{ definition.description }}</small> }
            @if (configuration().controls[key].touched && configuration().controls[key].invalid) {
              <small class="feedback error">Vérifiez le type et les limites du champ.</small>
            }
          </label>
        } @empty { <p class="muted">Ce protocole ne demande aucun paramètre.</p> }
      </div>
    }
  `,
})
export class ProtocolConfiguration {
  readonly protocol = input.required<Protocol>();
  readonly configuration = input.required<FormRecord<FormControl<Scalar | null>>>();
  protected readonly fields = fieldDefinitions;
}
