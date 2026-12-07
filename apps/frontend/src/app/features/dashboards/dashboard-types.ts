import { type CommandDefinition, type TelemetryDefinition } from '../profiles/profile-types';

export type WidgetKind = 'KPI' | 'GAUGE' | 'LINE' | 'MAP' | 'STATUS' | 'SWITCH' | 'BUTTON' | 'SLIDER';
export type BindingKind = 'TELEMETRY' | 'COMMAND' | 'DEVICE_STATUS';
export type Position = { lat: number; lon: number };
export type Value = number | string | boolean | Position;

export interface Binding {
  kind: BindingKind;
  device_id: string;
  definition_id: string | null;
  parameter_key: string | null;
  parameters: Partial<Record<string, Value | { lat: number | null; lon: number | null }>>;
}

export interface Widget {
  id: string;
  kind: WidgetKind;
  title: string;
  layout: { x: number; y: number; width: number; height: number };
  options: { minimum: number | null; maximum: number | null };
  bindings: Binding[];
}

export interface DashboardSummary {
  id: string;
  name: string;
  description: string;
  revision: number;
  updated_at: string;
  widget_count: number;
}

export interface Dashboard extends DashboardSummary { widgets: Widget[] }

export interface Source {
  id: string;
  name: string;
  telemetry: (TelemetryDefinition & {id: string})[];
  commands: (CommandDefinition & {id: string})[];
}

export interface Point { measured_at: string; value: Value }

export interface BindingData {
  available: boolean;
  device_name: string | null;
  label: string | null;
  unit: string | null;
  status: string | null;
  points: Point[];
  command_status: string | null;
  increment: number | null;
}

export interface WidgetData { id: string; bindings: BindingData[] }
export interface DashboardInventory { dashboards: number; widgets: number; owners: number }

export const PALETTE: readonly {kind: WidgetKind; label: string; icon: string; binding: BindingKind}[] = [
  {kind: 'KPI', label: 'Indicateur', icon: 'pi-hashtag', binding: 'TELEMETRY'},
  {kind: 'GAUGE', label: 'Jauge', icon: 'pi-gauge', binding: 'TELEMETRY'},
  {kind: 'LINE', label: 'Courbe', icon: 'pi-chart-line', binding: 'TELEMETRY'},
  {kind: 'MAP', label: 'Carte GPS', icon: 'pi-map-marker', binding: 'TELEMETRY'},
  {kind: 'STATUS', label: 'État', icon: 'pi-wifi', binding: 'DEVICE_STATUS'},
  {kind: 'SWITCH', label: 'Interrupteur', icon: 'pi-power-off', binding: 'COMMAND'},
  {kind: 'BUTTON', label: 'Bouton', icon: 'pi-play', binding: 'COMMAND'},
  {kind: 'SLIDER', label: 'Curseur', icon: 'pi-sliders-h', binding: 'COMMAND'},
];

export function emptyBinding(kind: BindingKind): Binding {
  return {kind, device_id: '', definition_id: null, parameter_key: null, parameters: {}};
}

export function isPosition(value: Value | undefined): value is Position {
  return typeof value === 'object' && value !== null &&
    Number.isFinite(value.lat) && Number.isFinite(value.lon);
}
