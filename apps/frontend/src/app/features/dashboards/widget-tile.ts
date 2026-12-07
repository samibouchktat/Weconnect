import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, effect, input, output, signal } from '@angular/core';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';

import { type BindingData, type Value, type Widget, isPosition } from './dashboard-types';
import { WidgetChart } from './widget-chart';
import { WidgetMap } from './widget-map';

const LABELS: Partial<Record<string, string>> = {
  ONLINE: 'En ligne', OFFLINE: 'Hors ligne', PENDING: 'En attente', DISABLED: 'Désactivé',
  DISPATCHED: 'Transmise', SUCCEEDED: 'Confirmée', FAILED: 'Échouée', EXPIRED: 'Expirée',
};

@Component({
  selector: 'wc-widget-tile',
  imports: [ButtonModule, DatePipe, TagModule, WidgetChart, WidgetMap],
  template: `
    @let source = readings()[0];
    @if (!source?.available && (widget().kind !== 'LINE' || !hasPoints())) {
      <p class="tile-empty">{{ editing() ? 'Choisissez une source dans les propriétés.' : 'Source indisponible.' }}</p>
    } @else {
      @switch (widget().kind) {
        @case ('KPI') {
          @if (source.points[0]; as point) {
            <div class="kpi">
              <strong>{{ format(point.value) }}</strong> <span>{{ source.unit }}</span>
              <small>{{ point.measured_at | date:'short' }}</small>
            </div>
          } @else { <p class="tile-empty">Aucune mesure reçue.</p> }
        }
        @case ('STATUS') {
          <div class="status">
            <p-tag [value]="labels[source.status ?? ''] ?? 'Inconnu'"
                   [severity]="source.status === 'ONLINE' ? 'success' : source.status === 'OFFLINE' ? 'warn' : 'secondary'" />
            <p>{{ source.device_name }}</p>
          </div>
        }
        @case ('MAP') {
          @if (positions()[0]; as coordinate) {
            @defer (on immediate) { <wc-widget-map [points]="positions()" /> }
            <p class="muted text-xs">{{ coordinate.lat.toFixed(5) }}, {{ coordinate.lon.toFixed(5) }}</p>
          } @else { <p class="tile-empty">Aucune position reçue.</p> }
        }
        @case ('LINE') {
          @if (hasPoints()) {
            @defer (on immediate) { <wc-widget-chart [widget]="widget()" [readings]="readings()" /> }
          } @else { <p class="tile-empty">Aucune mesure reçue.</p> }
        }
        @case ('GAUGE') {
          @if (hasPoints()) {
            @defer (on immediate) { <wc-widget-chart [widget]="widget()" [readings]="readings()" /> }
            @if (source.unit) { <p class="muted text-xs">{{ source.unit }}</p> }
          } @else { <p class="tile-empty">Aucune mesure reçue.</p> }
        }
        @case ('SWITCH') {
          @if (readings()[1]?.points?.[0]; as state) {
            <p class="muted">État mesuré · {{ format(state.value) }}</p>
          }
          <div class="control">
            <button pButton type="button" size="small" [disabled]="disabled()" (click)="trigger.emit(true)">Activer</button>
            <button pButton type="button" size="small" severity="secondary" [outlined]="true"
                    [disabled]="disabled()" (click)="trigger.emit(false)">Désactiver</button>
          </div>
        }
        @case ('BUTTON') {
          <div class="control">
            <button pButton type="button" size="small" [disabled]="disabled()"
                    (click)="trigger.emit(null)">{{ source.label ?? 'Envoyer la commande' }}</button>
          </div>
        }
        @case ('SLIDER') {
          <label class="field">Valeur à envoyer
            <input type="range" [min]="widget().options.minimum ?? 0" [max]="widget().options.maximum ?? 100"
                   [attr.step]="source.increment ?? 'any'" [value]="range()" [disabled]="disabled()"
                   (input)="range.set($any($event.target).valueAsNumber)">
          </label>
          <div class="control">
            <span>{{ format(range()) }}</span>
            <button pButton type="button" size="small" [disabled]="disabled()" (click)="trigger.emit(range())">Envoyer</button>
          </div>
        }
      }
      @if (source.command_status) {
        <p class="muted text-xs">Dernière commande · {{ labels[source.command_status] }}</p>
      }
    }
  `,
  styles: [
    ':host {display:flex;flex:1;min-height:0;min-width:0;flex-direction:column;gap:.35rem}',
    '.tile-empty {margin:auto 0;color:#566b81;font-size:.82rem}',
    '.kpi {margin:auto 0;color:#132b45;line-height:1.05}',
    '.kpi strong {font-size:clamp(1.3rem,3.2vw,2.5rem);font-weight:750;overflow-wrap:anywhere}',
    '.kpi span,.kpi small {color:#4d627a}.kpi small {display:block;margin-top:.55rem;font-size:.72rem}',
    '.status {margin:auto 0;display:flex;align-items:center;gap:.6rem;flex-wrap:wrap}',
    '.control {display:flex;align-items:center;flex-wrap:wrap;gap:.5rem;margin-top:auto}',
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WidgetTile {
  readonly widget = input.required<Widget>();
  readonly readings = input.required<BindingData[]>();
  readonly editing = input(false);
  readonly blocked = input(false);
  readonly trigger = output<Value | null>();
  protected readonly labels = LABELS;
  protected readonly range = signal(0);
  protected readonly disabled = computed(() => this.editing() || this.blocked());
  protected readonly positions = computed(() => (this.readings()[0]?.points ?? []).map(item => item.value).filter(isPosition));
  protected readonly hasPoints = computed(() => this.readings().some(item => item.available && item.points.length));

  constructor() {
    effect(() => {
      const bounds = this.widget().options;
      this.range.set(bounds.minimum ?? 0);
    });
  }

  protected format(value: Value): string {
    if (typeof value === 'boolean') return value ? 'Actif' : 'Inactif';
    if (typeof value === 'number') return value.toLocaleString('fr-FR', {maximumFractionDigits: 2});
    return typeof value === 'string' ? value : `${value.lat}, ${value.lon}`;
  }
}
