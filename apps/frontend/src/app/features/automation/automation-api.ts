import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';

import type { TypedValue } from '../profiles/profile-types';

export type Value = number | boolean | string | { lat: number | null; lon: number | null };
export type Operator = 'EQ' | 'NE' | 'GT' | 'GTE' | 'LT' | 'LTE';
export type Severity = 'INFO' | 'WARNING' | 'CRITICAL';
export type Condition = { definition_id: string; operator: Operator; value: Value | null };
export type CommandAction = {
  kind: 'COMMAND';
  device_id: string;
  definition_id: string;
  parameters: Partial<Record<string, Value>>;
};
export type AlertAction = { kind: 'EMAIL' | 'IN_APP'; severity: Severity; title: string; message: string };
export type Action = CommandAction | AlertAction;

export interface RuleDraft {
  name: string;
  description: string;
  device_id: string;
  trigger_definition_id: string;
  mode: 'AND' | 'OR';
  cooldown_seconds: number;
  conditions: Condition[];
  actions: Action[];
}
export interface Rule extends RuleDraft { id: string; enabled: boolean; revision: number }
export type RuleSummary = Pick<Rule, 'id' | 'name' | 'enabled' | 'revision'> & { updated_at: string };
export interface ConditionResult {
  key: string;
  operator: Operator;
  expected: Value;
  actual: Value | null;
  result: 'MATCH' | 'NO_MATCH' | 'MISSING' | 'INVALID';
}
export interface Simulation { matched: boolean | null; decision: string; conditions: ConditionResult[]; actions: Action[] }
export interface Execution {
  id: string;
  event_id: string;
  executed_at: string;
  outcome: 'TRIGGERED' | 'COOLDOWN';
  actions: { kind: Action['kind']; status: string; detail: string | null }[];
  configuration: RuleDraft;
  evaluation: { conditions: ConditionResult[] };
}
export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  severity: Severity;
  device_name: string;
  rule_name: string;
  created_at: string;
  read_at: string | null;
}

export const OPERATORS: ReadonlyArray<{key: Operator; label: string}> = [
  {key:'EQ', label:'Égal à'}, {key:'NE',label:'Différent de'},
  {key:'GT',label:'Supérieur à'}, {key:'GTE',label:'Supérieur ou égal à'},
  {key:'LT',label:'Inférieur à'}, {key:'LTE',label:'Inférieur ou égal à'},
];
export const ACTION_LABELS = { COMMAND:'Commande IoT', IN_APP:'Alerte interne', EMAIL:'E-mail' };
export const RESULT_LABELS: Partial<Record<string, string>> = {
  MATCH:'Vraie', NO_MATCH:'Fausse', MISSING:'Valeur manquante', INVALID:'Valeur invalide',
  TRIGGERED:'Déclenchement', COOLDOWN:'Temporisation en cours', ALREADY_MATCHED:'Condition déjà vraie',
  INCOMPLETE:'Mesures incomplètes', PENDING:'En attente', DISPATCHED:'Transmise',
  SUCCEEDED:'Acquittée', FAILED:'Échec', EXPIRED:'Expirée', ACCEPTED:'Acceptée', RETRY_PENDING:'Nouvelle tentative prévue',
  EMAIL_UNVERIFIED:'Adresse e-mail non vérifiée', RECIPIENT_UNAVAILABLE:'Destinataire indisponible',
  SMTP_UNAVAILABLE:'Serveur SMTP indisponible', SMTP_RESULT_AMBIGUOUS:'Résultat SMTP incertain',
  SMTP_IN_FLIGHT:'Soumission SMTP en cours', SMTP_INVALID_HEADER:'En-tête SMTP invalide',
  SMTP_NOT_CONFIGURED:'Serveur SMTP non configuré', SMTP_TLS_REQUIRED:'Connexion SMTP chiffrée requise',
};

export function complete(value: Value | null | undefined): value is Value {
  return value !== null && value !== undefined &&
    (typeof value !== 'object' || (value.lat !== null && value.lon !== null));
}

export function operatorOptions(field: TypedValue) {
  return ['INTEGER','NUMBER'].includes(field.data_type) ? OPERATORS : OPERATORS.slice(0,2);
}

export function valueText(value: Value | null): string {
  if (value === null) return '—';
  if (typeof value === 'boolean') return value ? 'Oui' : 'Non';
  if (typeof value === 'object') return `${value.lat}, ${value.lon}`;
  return String(value);
}

const ROOT = '/api/v1/rules';
const INBOX = '/api/v1/notifications';

@Injectable({providedIn:'root'})
export class AutomationApi {
  private readonly http = inject(HttpClient);

  list(offset: number) { return this.http.get<RuleSummary[]>(ROOT, {params:{offset,limit:21}}); }
  inventory() { return this.http.get<{rules:number; enabled:number}>('/api/v1/admin/rules'); }
  detail(id: string) { return this.http.get<Rule>(`${ROOT}/${id}`); }
  save(draft: RuleDraft, previous?: Rule) {
    return previous ? this.http.patch<Rule>(`${ROOT}/${previous.id}`, {
      revision:previous.revision, configuration:draft,
    }) : this.http.post<Rule>(ROOT, draft);
  }
  activate(rule: Rule, enabled: boolean) {
    return this.http.patch<Rule>(`${ROOT}/${rule.id}`, {revision:rule.revision, enabled});
  }
  remove(rule: Rule) { return this.http.delete<void>(`${ROOT}/${rule.id}`); }
  history(id: string, offset: number) {
    return this.http.get<Execution[]>(`${ROOT}/${id}/executions`, {params:{offset,limit:21}});
  }
  simulate(id: string, values: Record<string, Value>) {
    return this.http.post<Simulation>(`${ROOT}/${id}/dry-run`, {values});
  }
  inbox(offset: number) {
    return this.http.get<{items:NotificationItem[]; unread:number}>(INBOX,{params:{offset,limit:21}});
  }
  mark(id: string, read: boolean) {
    return this.http.patch<NotificationItem>(`${INBOX}/${id}`, {read});
  }
  notificationTicket() {
    return this.http.post<{ticket:string}>('/api/v1/ws-ticket',{notifications:true});
  }
}
