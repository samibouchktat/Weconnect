import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { finalize } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { DashboardApi } from '../dashboards/dashboard-api';
import type { Source } from '../dashboards/dashboard-types';
import {
  ACTION_LABELS, AutomationApi, RESULT_LABELS, complete, valueText,
  type Execution, type Rule, type RuleDraft, type RuleSummary, type Simulation, type Value,
} from './automation-api';
import { emptyDraft, RuleForm } from './rule-form';
import { TypedValueField } from './typed-value-field';

@Component({
  imports:[ButtonModule, DatePipe, TagModule, RuleForm, TypedValueField],
  templateUrl:'./rules-page.html',
  changeDetection:ChangeDetectionStrategy.OnPush,
})
export class RulesPage {
  private readonly api = inject(AutomationApi);
  private readonly catalog = inject(DashboardApi);
  private readonly destroy = inject(DestroyRef);
  protected readonly admin = inject(ActivatedRoute).snapshot.data['admin'] === true;
  protected readonly stats = signal<{rules:number; enabled:number}|null>(null);
  protected readonly rows = signal<RuleSummary[]>([]);
  protected readonly sources = signal<Source[]>([]);
  protected readonly selected = signal<Rule|null>(null);
  protected readonly draft = signal<RuleDraft|null>(null);
  protected readonly history = signal<Execution[]>([]);
  protected readonly simulation = signal<Simulation|null>(null);
  protected readonly sample = signal<Partial<Record<string,Value>>>({});
  protected readonly removing = signal(false);
  protected readonly confirming = signal(false);
  protected readonly busy = signal(false);
  protected readonly loading = signal(false);
  protected readonly sourceLoading = signal(false);
  protected readonly offset = signal(0);
  protected readonly historyOffset = signal(0);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly actionLabels = ACTION_LABELS;
  protected readonly status = RESULT_LABELS;
  protected readonly valueText = valueText;
  protected readonly simulationFields = computed(() => {
    const rule = this.selected();
    if (!rule) return [];
    const relevant = new Set([rule.trigger_definition_id,...rule.conditions.map(row=>row.definition_id)]);
    return this.sources().find(row=>row.id===rule.device_id)?.telemetry.filter(row=>relevant.has(row.id)) ?? [];
  });

  constructor() {
    if (this.admin) {
      this.api.inventory().pipe(takeUntilDestroyed(this.destroy)).subscribe({
        next: stats=>this.stats.set(stats),
        error: error=>this.showError(error,'Statistiques indisponibles.'),
      });
    } else {
      this.load(0);
      this.search('');
    }
  }

  protected load(offset:number) {
    if (offset<0) return;
    this.loading.set(true);
    this.api.list(offset).pipe(takeUntilDestroyed(this.destroy),finalize(()=>this.loading.set(false))).subscribe({
      next: rows=> {this.rows.set(rows); this.offset.set(offset);},
      error: error=>this.showError(error,'Impossible de charger les règles.'),
    });
  }

  protected search(query:string) {
    if (this.sourceLoading()) return;
    this.sourceLoading.set(true);
    this.catalog.sources(query.trim()).pipe(takeUntilDestroyed(this.destroy),
      finalize(()=>this.sourceLoading.set(false))).subscribe({
      next: rows=> {
        const current = this.draft() ?? this.selected();
        const bound = new Set([current?.device_id,...(current?.actions.flatMap(item =>
          item.kind==='COMMAND' ? [item.device_id] : []) ?? [])]);
        const devices = new Map(this.sources().filter(item=>bound.has(item.id)).map(item=>[item.id,item]));
        rows.forEach(item=>devices.set(item.id,item));
        this.sources.set([...devices.values()]);
      },
      error: error=>this.showError(error,'Impossible de charger les équipements.'),
    });
  }

  protected open(id:string) {
    if (this.busy()) return;
    this.reset();
    this.busy.set(true);
    this.api.detail(id).pipe(takeUntilDestroyed(this.destroy),finalize(()=>this.busy.set(false))).subscribe({
      next: rule=> {this.selected.set(rule); this.refreshHistory(0);},
      error: error=>this.showError(error,'Impossible d’ouvrir cette règle.'),
    });
  }

  protected newRule() {
    this.reset();
    this.selected.set(null);
    this.draft.set(emptyDraft());
  }

  protected edit(rule:Rule) {
    this.reset();
    const {id,enabled,revision,...draft}=rule;
    this.draft.set(draft);
  }

  protected save(draft:RuleDraft) {
    if (this.busy()) return;
    this.error.set('');
    this.busy.set(true);
    this.api.save(draft,this.selected() ?? undefined).pipe(takeUntilDestroyed(this.destroy),
      finalize(()=>this.busy.set(false))).subscribe({
      next: rule=> {
        this.draft.set(null);
        this.selected.set(rule);
        this.notice.set('Règle enregistrée.');
        this.load(0);
        this.refreshHistory(0);
      },
      error: error=>this.showError(error,'Impossible d’enregistrer la règle.'),
    });
  }

  protected toggle(rule:Rule) {
    if (this.busy()) return;
    this.error.set('');
    this.busy.set(true);
    this.api.activate(rule,!rule.enabled).pipe(takeUntilDestroyed(this.destroy),
      finalize(()=>this.busy.set(false))).subscribe({
      next: updated=> {
        this.selected.set(updated);
        this.confirming.set(false);
        this.simulation.set(null);
        this.notice.set(updated.enabled?'Règle activée.':'Règle mise en pause.');
        this.load(this.offset());
      },
      error: error=>this.showError(error,'Impossible de modifier l’activation.'),
    });
  }

  protected remove(rule:Rule) {
    if (this.busy()) return;
    this.error.set('');
    this.busy.set(true);
    this.api.remove(rule).pipe(takeUntilDestroyed(this.destroy),
      finalize(()=>this.busy.set(false))).subscribe({
      next: ()=> {
        this.close();
        this.notice.set('Règle archivée.');
        this.load(0);
      },
      error: error=>this.showError(error,'Impossible d’archiver la règle.'),
    });
  }

  protected close() {
    this.reset();
    this.selected.set(null);
  }

  protected refreshHistory(offset = this.historyOffset()) {
    const id = this.selected()?.id;
    if (!id || offset<0) return;
    this.api.history(id,offset).pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: rows=> {
        if (id!==this.selected()?.id) return;
        this.history.set(rows);
        this.historyOffset.set(offset);
      },
      error: error=>this.showError(error,'Historique indisponible.'),
    });
  }

  protected setSample(key:string,value:Value|null) {
    const values={...this.sample()};
    if(value===null) delete values[key];
    else values[key]=value;
    this.sample.set(values);
    this.simulation.set(null);
  }

  protected simulate(rule:Rule) {
    if (this.busy()) return;
    this.error.set('');
    this.busy.set(true);
    const values = Object.fromEntries(Object.entries(this.sample()).filter(([,value])=>complete(value))) as Record<string,Value>;
    this.api.simulate(rule.id,values).pipe(takeUntilDestroyed(this.destroy),
      finalize(()=>this.busy.set(false))).subscribe({
      next: output=>this.simulation.set(output),
      error: error=>this.showError(error,'La simulation a échoué.'),
    });
  }

  private reset() {
    this.draft.set(null);
    this.sample.set({});
    this.simulation.set(null);
    this.removing.set(false);
    this.confirming.set(false);
    this.error.set('');
    this.notice.set('');
  }

  private showError(error:unknown,message:string) {
    this.error.set(errorMessage(error,message));
  }
}
