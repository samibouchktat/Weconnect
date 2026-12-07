import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';

import { type CommandParameter, type DataType } from '../profiles/profile-types';
import { type Binding, type Source, type Widget, emptyBinding } from './dashboard-types';

const NUMERIC = new Set<DataType>(['NUMBER', 'INTEGER']);

@Component({
  selector: 'wc-widget-properties',
  imports: [FormsModule, ButtonModule],
  templateUrl: './widget-properties.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WidgetProperties {
  readonly widget = input.required<Widget>();
  readonly sources = input.required<readonly Source[]>();
  readonly changed = output<Widget>();
  readonly moved = output<Widget['layout']>();
  readonly removed = output<void>();

  protected configuration(update: Partial<Widget>): void {
    this.changed.emit({...this.widget(), ...update});
  }

  protected move(field: keyof Widget['layout'], value: number | null): void {
    if (value !== null && Number.isInteger(value)) this.moved.emit({...this.widget().layout, [field]: value});
  }

  protected changeDevice(index: number, device_id: string): void {
    const widget = this.widget();
    const bindings = [...widget.bindings];
    bindings[index] = {...emptyBinding(bindings[index].kind), device_id};
    if (widget.kind === 'SWITCH' && index === 0 && bindings[1]) {
      bindings[1] = {...emptyBinding('TELEMETRY'), device_id};
    }
    this.configuration({bindings});
  }

  protected changeDefinition(index: number, definition_id: string): void {
    const bindings = [...this.widget().bindings];
    bindings[index] = {...bindings[index], definition_id: definition_id || null, parameter_key: null, parameters: {}};
    this.configuration({bindings});
  }

  protected setControl(index: number, parameter_key: string): void {
    const widget = this.widget();
    const binding = widget.bindings[index];
    const parameters = {...binding.parameters};
    delete parameters[parameter_key];
    const bindings = widget.bindings.map((item, i) => i === index
      ? {...item, parameter_key: parameter_key || null, parameters}
      : item);
    this.configuration({bindings});
  }

  protected append(): void {
    const widget = this.widget();
    const item = emptyBinding('TELEMETRY');
    if (widget.kind === 'SWITCH') item.device_id = widget.bindings[0].device_id;
    this.configuration({bindings: [...widget.bindings, item]});
  }

  protected remove(index: number): void {
    this.configuration({bindings: this.widget().bindings.filter((_, i) => index !== i)});
  }

  protected options(binding: Binding) {
    const device = this.sources().find(item => item.id === binding.device_id);
    if (binding.kind === 'COMMAND') return device?.commands ?? [];
    return (device?.telemetry ?? []).filter(item => {
      switch (this.widget().kind) {
        case 'LINE':
        case 'GAUGE': return NUMERIC.has(item.data_type);
        case 'MAP': return item.data_type === 'LOCATION';
        case 'SWITCH': return item.data_type === 'BOOLEAN';
        default: return item.data_type !== 'LOCATION';
      }
    });
  }

  protected parameters(binding: Binding): readonly CommandParameter[] {
    return this.sources().find(item => item.id === binding.device_id)?.commands
      .find(item => item.id === binding.definition_id)?.parameters ?? [];
  }

  protected controlOptions(binding: Binding): readonly CommandParameter[] {
    const kind = this.widget().kind;
    return this.parameters(binding).filter(
      item => kind === 'SWITCH' ? item.data_type === 'BOOLEAN' : NUMERIC.has(item.data_type),
    );
  }

  protected setParameter(index: number, key: string, value: Binding['parameters'][string] | null): void {
    const bindings = [...this.widget().bindings];
    const parameters = {...bindings[index].parameters};
    if (value === null) delete parameters[key];
    else parameters[key] = value;
    bindings[index] = {...bindings[index], parameters};
    this.configuration({bindings});
  }

  protected axis(binding: Binding, key: string, part: 'lat' | 'lon'): number | null {
    const value = binding.parameters[key];
    return value && typeof value === 'object' ? value[part] : null;
  }

  protected updateAxis(index: number, key: string, part: 'lat' | 'lon', value: number | null): void {
    const current = this.widget().bindings[index].parameters[key];
    const coords = current && typeof current === 'object' ? current : {lat: null, lon: null};
    const next = {...coords, [part]: value};
    this.setParameter(index, key, next.lat === null && next.lon === null ? null : next);
  }
}
