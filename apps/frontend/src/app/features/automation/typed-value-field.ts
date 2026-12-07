import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { FormsModule } from '@angular/forms';

import type { TypedValue } from '../profiles/profile-types';
import type { Value } from './automation-api';

@Component({
  selector:'wc-typed-value',
  imports:[FormsModule],
  changeDetection:ChangeDetectionStrategy.OnPush,
  template:`
    @let schema = field();
    @switch (schema.data_type) {
      @case ('BOOLEAN') {
        <label class="field">{{ label() }}
          <select [ngModel]="value()" (ngModelChange)="changed.emit($event)">
            <option [ngValue]="null">Choisir</option>
            <option [ngValue]="true">Oui</option><option [ngValue]="false">Non</option>
          </select>
        </label>
      }
      @case ('STRING') {
        <label class="field">{{ label() }}
          @if (schema.constraints.choices?.length) {
            <select [ngModel]="value()" (ngModelChange)="changed.emit($event)">
              <option [ngValue]="null">Choisir</option>
              @for (choice of schema.constraints.choices; track choice) {
                <option [ngValue]="choice">{{ choice }}</option>
              }
            </select>
          } @else {
            <input [ngModel]="value()" (ngModelChange)="changed.emit($event || null)"
                   [attr.maxlength]="schema.constraints.max_length ?? 1024">
          }
        </label>
      }
      @case ('LOCATION') {
        <div class="grid gap-2 sm:grid-cols-2">
          <label class="field">{{ label() }} · Latitude
            <input type="number" min="-90" max="90" step="any"
                   [ngModel]="coordinate('lat')" (ngModelChange)="setCoordinate('lat',$event)">
          </label>
          <label class="field">{{ label() }} · Longitude
            <input type="number" min="-180" max="180" step="any"
                   [ngModel]="coordinate('lon')" (ngModelChange)="setCoordinate('lon',$event)">
          </label>
        </div>
      }
      @default {
        <label class="field">{{ label() }}
          <input type="number" [attr.step]="schema.data_type === 'INTEGER' ? 1 : 'any'"
                 [attr.min]="schema.constraints.minimum" [attr.max]="schema.constraints.maximum"
                 [ngModel]="value()" (ngModelChange)="changed.emit($event)">
        </label>
      }
    }
  `,
})
export class TypedValueField {
  readonly field = input.required<TypedValue>();
  readonly label = input.required<string>();
  readonly value = input<Value | null>(null);
  readonly changed = output<Value | null>();

  protected coordinate(part: 'lat' | 'lon') {
    const value = this.value();
    return value && typeof value === 'object' ? value[part] : null;
  }

  protected setCoordinate(part: 'lat' | 'lon', value: number | null) {
    const point = {lat:this.coordinate('lat'), lon:this.coordinate('lon'), [part]:value};
    this.changed.emit(point.lat !== null || point.lon !== null ? point : null);
  }
}
