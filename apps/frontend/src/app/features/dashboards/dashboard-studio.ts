import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { GridType, Gridster, GridsterItem, type GridsterConfig, type GridsterItemConfig } from 'angular-gridster2';
import { ButtonModule } from 'primeng/button';
import { Subscription, finalize } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { DashboardApi } from './dashboard-api';
import { type BindingData, type Dashboard, type Source, type Value, type Widget, type WidgetKind,
         PALETTE, emptyBinding } from './dashboard-types';
import { WidgetProperties } from './widget-properties';
import { WidgetTile } from './widget-tile';

interface Action { widget: Widget; value: Value | null; requestId: string; revision: number }
type GridItem = GridsterItemConfig & { widgetId: string };
const MIN_SIZE: Record<WidgetKind, [number, number]> = {
  KPI: [3, 2], STATUS: [3, 2], LINE: [6, 4], GAUGE: [4, 4], MAP: [6, 4],
  BUTTON: [3, 3], SWITCH: [4, 3], SLIDER: [4, 3],
};

@Component({
  imports: [FormsModule, Gridster, GridsterItem, RouterLink, ButtonModule, WidgetProperties, WidgetTile],
  templateUrl: './dashboard-studio.html',
  styleUrl: './dashboard-studio.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DashboardStudio {
  private readonly api = inject(DashboardApi);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly id = this.route.snapshot.paramMap.get('id') ?? '';
  private readonly requests = new Subscription();
  private saved?: Dashboard;
  private live?: WebSocket;
  private reload?: number;
  private reconnect?: number;
  private fetching = false;
  private needsRefresh = false;
  private disposed = false;
  protected readonly palette = PALETTE;
  protected readonly board = signal<Dashboard | null>(null);
  protected readonly editing = signal(this.route.snapshot.queryParamMap.get('edition') === '1');
  protected readonly selected = signal('');
  protected readonly active = computed(() => this.board()?.widgets.find(item => item.id === this.selected()));
  protected readonly sources = signal<Source[]>([]);
  protected readonly sourceQuery = signal('');
  protected readonly readings = signal(new Map<string, BindingData[]>());
  protected readonly saving = signal(false);
  protected readonly connected = signal(false);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly action = signal<Action | null>(null);
  protected readonly executing = signal(false);
  protected readonly removing = signal(false);
  protected readonly items = computed<GridItem[]>(() => (this.board()?.widgets ?? []).map(widget => ({
    widgetId: widget.id, x: widget.layout.x, y: widget.layout.y,
    cols: widget.layout.width, rows: widget.layout.height,
  })));
  protected readonly widgets = computed(() => new Map((this.board()?.widgets ?? []).map(item => [item.id, item])));
  protected readonly options = computed<GridsterConfig>(() => ({
    gridType: GridType.VerticalFixed, fixedRowHeight: 63, margin: 12,
    minCols: 12, maxCols: 12, minRows: 6, maxRows: 72,
    minItemCols: 2, minItemRows: 2, defaultItemCols: 2, defaultItemRows: 2, maxItemRows: 12,
    mobileBreakpoint: 600, disableAutoPositionOnConflict: true, pushItems: false,
    draggable: {enabled: this.editing(), ignoreContent: true, dragHandleClass: 'studio-handle'},
    resizable: {enabled: this.editing()},
    enableEmptyCellDrop: this.editing(),
    emptyCellDropCallback: (event, item) => this.addDropped(event, item),
    itemChangeCallback: item => {
      const {widgetId, x, y, cols, rows} = item as GridItem;
      queueMicrotask(() => {
        if (!this.disposed && this.editing()) this.reposition(widgetId, {x, y, width: cols, height: rows});
      });
    },
  }));

  constructor() {
    this.requests.add(this.api.get(this.id).subscribe({
      next: board => {
        this.saved = board;
        this.board.set(board);
        this.refreshData();
        this.connect();
        if (this.editing()) this.searchSources();
      },
      error: error => this.error.set(errorMessage(error, 'Tableau de bord indisponible.')),
    }));
    const tick = window.setInterval(() => this.refreshData(), 8000);
    inject(DestroyRef).onDestroy(() => {
      this.disposed = true;
      window.clearInterval(tick);
      window.clearTimeout(this.reload);
      window.clearTimeout(this.reconnect);
      this.requests.unsubscribe();
      this.live?.close();
    });
  }

  protected modify(fields: Partial<Dashboard>): void {
    this.board.update(board => board && ({...board, ...fields}));
  }

  protected edit(): void {
    this.notice.set('');
    this.error.set('');
    this.action.set(null);
    this.editing.set(true);
    this.searchSources();
  }

  protected cancel(): void {
    if (this.saved) this.board.set(this.saved);
    this.editing.set(false);
    this.selected.set('');
    this.error.set('');
  }

  protected searchSources(): void {
    this.requests.add(this.api.sources(this.sourceQuery().trim()).subscribe({
      next: items => {
        const bound = new Set(
          this.board()?.widgets.flatMap(widget => widget.bindings.map(binding => binding.device_id)) ?? [],
        );
        const combined = new Map(this.sources().filter(item => bound.has(item.id)).map(item => [item.id,item]));
        items.forEach(item => combined.set(item.id,item));
        this.sources.set([...combined.values()]);
      },
      error: error => this.error.set(errorMessage(error, 'Équipements indisponibles.')),
    }));
  }

  protected drag(event: DragEvent, kind: WidgetKind): void {
    event.dataTransfer?.setData('text/plain', kind);
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
  }

  private addDropped(event: DragEvent, item: GridsterItemConfig): void {
    const kind = this.palette.find(choice => choice.kind === event.dataTransfer?.getData('text/plain'))?.kind;
    if (kind) this.add(kind, item.x, item.y);
  }

  protected add(kind: WidgetKind, x?: number, y?: number): void {
    const board = this.board();
    const offering = this.palette.find(item => item.kind === kind);
    if (!board || !offering || !this.editing()) return;
    if (board.widgets.length >= 20) {
      this.error.set('Ce tableau contient déjà 20 widgets.');
      return;
    }
    const [width,height] = MIN_SIZE[kind];
    let layout: Widget['layout'] | undefined;
    if (x !== undefined && y !== undefined && this.free({x,y,width,height})) layout = {x,y,width,height};
    for (let row = 0; !layout && row + height <= 72; row++) {
      for (let col = 0; col + width <= 12; col++) {
        const candidate = {x:col,y:row,width,height};
        if (this.free(candidate)) { layout = candidate; break; }
      }
    }
    if (!layout) { this.error.set('La grille est pleine.'); return; }
    const id = crypto.randomUUID();
    const bounded = kind === 'GAUGE' || kind === 'SLIDER';
    this.modify({widgets:[...board.widgets, {
      id, kind, title:offering.label, layout,
      options:{minimum:bounded ? 0 : null, maximum:bounded ? 100 : null},
      bindings:[emptyBinding(offering.binding)],
    }]});
    this.error.set('');
    this.selected.set(id);
  }

  protected reposition(id: string, layout: Widget['layout']): void {
    const widget = this.widgets().get(id);
    if (!widget || JSON.stringify(widget.layout) === JSON.stringify(layout)) return;
    if (!this.free(layout, id)) { this.error.set('Cette position chevauche un widget ou dépasse la grille.'); return; }
    this.error.set('');
    this.update({...widget, layout});
  }

  private free(layout: Widget['layout'], skip?: string): boolean {
    if (layout.x < 0 || layout.y < 0 || layout.width < 2 || layout.height < 2 || layout.height > 12
        || layout.x + layout.width > 12 || layout.y + layout.height > 72) return false;
    return !this.board()?.widgets.some(widget => {
      const item = widget.layout;
      return widget.id !== skip && layout.x < item.x + item.width && item.x < layout.x + layout.width
        && layout.y < item.y + item.height && item.y < layout.y + layout.height;
    });
  }

  protected update(item: Widget): void {
    this.board.update(board => board && ({
      ...board, widgets:board.widgets.map(old => old.id === item.id ? item : old),
    }));
  }

  protected removeWidget(id: string): void {
    this.board.update(board => board && ({...board, widgets:board.widgets.filter(item => item.id !== id)}));
    this.selected.set('');
  }

  protected save(): void {
    const board = this.board();
    if (!board || this.saving()) return;
    this.error.set('');
    if (!board.name.trim() || board.widgets.some(widget => !widget.title.trim() ||
        widget.bindings.some(binding => !binding.device_id ||
          (binding.kind !== 'DEVICE_STATUS' && !binding.definition_id)))) {
      this.error.set('Renseignez le nom, les titres et les sources avant de sauvegarder.');
      return;
    }
    this.saving.set(true);
    this.requests.add(this.api.save(board).pipe(finalize(() => this.saving.set(false))).subscribe({
      next: stored => {
        this.saved = stored;
        this.board.set(stored);
        this.editing.set(false);
        this.selected.set('');
        this.notice.set('Tableau enregistré.');
        this.refreshData();
        void this.router.navigate([], {relativeTo:this.route, queryParams:{edition:null}, queryParamsHandling:'merge'});
      },
      error: error => this.error.set(errorMessage(error, 'La sauvegarde a échoué.')),
    }));
  }

  protected delete(): void {
    if (this.saving()) return;
    this.saving.set(true);
    this.requests.add(this.api.remove(this.id).pipe(finalize(() => this.saving.set(false))).subscribe({
      next: () => void this.router.navigateByUrl('/tableaux'),
      error: error => this.error.set(errorMessage(error, 'Impossible de supprimer ce tableau.')),
    }));
  }

  protected dataFor(widget: Widget): BindingData[] {
    if (this.editing()) {
      const original = this.saved?.widgets.find(item => item.id === widget.id);
      if (!original || JSON.stringify(original.bindings) !== JSON.stringify(widget.bindings)) return [];
    }
    return this.readings().get(widget.id) ?? [];
  }

  protected prepare(widget: Widget, value: Value | null): void {
    const board = this.board();
    if (!board || this.editing() || this.executing()) return;
    this.error.set('');
    this.action.set({widget, value, revision:board.revision, requestId:crypto.randomUUID()});
  }

  protected execute(): void {
    const action = this.action();
    if (!action || this.editing() || this.executing()) return;
    this.error.set('');
    this.executing.set(true);
    this.requests.add(this.api.action(this.id, action.widget.id, action.requestId, action.revision, action.value)
      .pipe(finalize(() => this.executing.set(false))).subscribe({
        next: () => {
          this.action.set(null);
          this.notice.set('Commande envoyée. Confirmation attendue de l’équipement.');
          this.refreshData();
        },
        error: error => this.error.set(errorMessage(error, 'Impossible d’envoyer la commande.')),
      }));
  }

  private refreshData(): void {
    if (this.disposed || !this.saved) return;
    if (this.fetching) {this.needsRefresh = true; return;}
    this.fetching = true;
    this.requests.add(this.api.data(this.id).pipe(finalize(() => {
      this.fetching = false;
      if (this.needsRefresh) {this.needsRefresh = false; this.scheduleRefresh();}
    })).subscribe({
      next: rows => this.readings.set(new Map(rows.map(row => [row.id,row.bindings]))),
      error: error => this.error.set(errorMessage(error, 'Impossible de lire les mesures actuelles.')),
    }));
  }

  private scheduleRefresh(): void {
    if (this.reload !== undefined) return;
    this.reload = window.setTimeout(() => {this.reload = undefined; this.refreshData();}, 220);
  }

  private connect(): void {
    if (this.disposed) return;
    this.requests.add(this.api.ticket(this.id).subscribe({
      next: grant => {
        const url = new URL('/ws', window.location.href);
        url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
        const socket = new WebSocket(url);
        this.live = socket;
        socket.onopen = () => socket.send(grant.ticket);
        socket.onmessage = (message: MessageEvent<string>) => {
          const type = (JSON.parse(message.data) as {type: string}).type;
          if (type === 'subscribed') this.connected.set(true);
          if (type === 'subscribed' || type === 'dashboard.updated') this.scheduleRefresh();
        };
        socket.onclose = () => {this.connected.set(false); this.scheduleReconnect();};
      },
      error: error => {
        if (error.status !== 401 && error.status !== 403 && error.status !== 404) this.scheduleReconnect();
      },
    }));
  }

  private scheduleReconnect(): void {
    if (!this.disposed) this.reconnect = window.setTimeout(() => this.connect(), 4500);
  }
}
