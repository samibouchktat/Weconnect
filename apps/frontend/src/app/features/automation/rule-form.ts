import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';

import type { Source } from '../dashboards/dashboard-types';
import {
  ACTION_LABELS, complete, operatorOptions,
  type Action, type Condition, type RuleDraft, type Value,
} from './automation-api';
import { TypedValueField } from './typed-value-field';

export function emptyDraft(): RuleDraft {
  return {
    name:'', description:'', device_id:'', trigger_definition_id:'', mode:'AND', cooldown_seconds:60,
    conditions:[{definition_id:'',operator:'EQ',value:null}], actions:[newAction('IN_APP')],
  };
}

function newAction(kind: Action['kind']): Action {
  return kind === 'COMMAND'
    ? {kind,device_id:'',definition_id:'',parameters:{}}
    : {kind,severity:'INFO',title:'',message:''};
}

@Component({
  selector:'wc-rule-form',
  imports:[FormsModule,ButtonModule,TypedValueField],
  templateUrl:'./rule-form.html',
  changeDetection:ChangeDetectionStrategy.OnPush,
})
export class RuleForm {
  readonly draft = input.required<RuleDraft>();
  readonly sources = input.required<Source[]>();
  readonly saving = input(false);
  readonly saved = output<RuleDraft>();
  readonly cancelled = output<void>();
  readonly changed = output<RuleDraft>();
  readonly search = output<string>();
  protected readonly filter = signal('');
  protected readonly error = signal('');
  protected readonly source = computed(() => this.sources().find(row => row.id === this.draft().device_id));
  protected readonly operatorOptions = operatorOptions;
  protected readonly actionLabels = ACTION_LABELS;

  protected update(fields: Partial<RuleDraft>): void {
    this.error.set('');
    this.changed.emit({...this.draft(),...fields});
  }

  protected applySource(device_id: string) {
    const rule = this.draft();
    if (rule.device_id === device_id) return;
    this.update({
      device_id,trigger_definition_id:'',
      conditions:rule.conditions.map(() => ({definition_id:'',operator:'EQ',value:null})),
    });
  }

  protected condition(index: number, fields: Partial<Condition>) {
    this.update({conditions:this.draft().conditions.map((row,position) => position === index ? {...row,...fields} : row)});
  }

  protected appendCondition() {
    this.update({conditions:[...this.draft().conditions,{definition_id:'',operator:'EQ',value:null}]});
  }

  protected removeCondition(index: number) {
    this.update({conditions:this.draft().conditions.filter((_,position) => position !== index)});
  }

  protected action(index: number, item: Action) {
    this.update({actions:this.draft().actions.map((action, position) => position === index ? item : action)});
  }

  protected actionKind(index: number, kind: Action['kind']) {
    this.action(index,newAction(kind));
  }

  protected appendAction() {
    this.update({actions:[...this.draft().actions,newAction('IN_APP')]});
  }

  protected removeAction(index: number) {
    this.update({actions:this.draft().actions.filter((_,position) => position !== index)});
  }

  protected commands(device: string) {
    return this.sources().find(row => row.id === device)?.commands ?? [];
  }

  protected setParameter(index:number, key:string, value:Value|null) {
    const action = this.draft().actions[index];
    if (action.kind !== 'COMMAND') return;
    const parameters = {...action.parameters};
    if (value === null) delete parameters[key];
    else parameters[key] = value;
    this.action(index,{...action,parameters});
  }

  protected submit(): void {
    const rule = this.draft();
    if (!rule.name.trim() || !rule.device_id || !rule.trigger_definition_id ||
        !Number.isInteger(rule.cooldown_seconds) || rule.cooldown_seconds < 0 || rule.cooldown_seconds > 86400 ||
        rule.conditions.some(item => !item.definition_id || !complete(item.value)) ||
        rule.actions.some(item => item.kind === 'COMMAND'
          ? !item.device_id || !item.definition_id || Object.values(item.parameters).some(value => !complete(value))
          : !item.title.trim() || !item.message.trim())) {
      this.error.set('Renseignez la source, les valeurs des conditions et les paramètres des actions.');
      return;
    }
    this.saved.emit(rule);
  }
}
