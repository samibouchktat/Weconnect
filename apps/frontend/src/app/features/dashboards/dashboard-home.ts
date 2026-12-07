import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormControl, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { finalize } from 'rxjs';

import { errorMessage } from '../../core/identity';
import { DashboardApi } from './dashboard-api';
import { type DashboardInventory, type DashboardSummary } from './dashboard-types';

@Component({
  imports: [ButtonModule, DatePipe, ReactiveFormsModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="content-shell">
      <header class="page-header">
        <div>
          <h1>{{ admin ? 'Supervision des tableaux' : 'Tableaux de bord' }}</h1>
          <p>{{ admin ? 'Consultez les volumes de configuration.' : 'Composez vos tableaux avec les mesures et commandes de vos équipements.' }}</p>
        </div>
        @if (!admin && !creating()) {
          <button pButton type="button" (click)="creating.set(true)">
            <i pButtonIcon class="pi pi-plus" aria-hidden="true"></i><span pButtonLabel>Nouveau tableau</span>
          </button>
        }
      </header>

      @if (error()) { <p class="feedback error" role="alert">{{ error() }}</p> }
      @if (admin) {
        @if (inventory(); as totals) {
          <div class="workspace-grid">
            <div class="form-card"><p>Tableaux</p><strong class="text-2xl">{{ totals.dashboards }}</strong></div>
            <div class="form-card"><p>Widgets</p><strong class="text-2xl">{{ totals.widgets }}</strong></div>
            <div class="form-card"><p>Comptes clients équipés</p><strong class="text-2xl">{{ totals.owners }}</strong></div>
          </div>
        } @else if (!error()) { <p role="status">Chargement des statistiques…</p> }
      } @else {
        @if (creating()) {
          <form class="form-card field-stack section-space" (submit)="$event.preventDefault(); create()">
            <label class="field">Nom du tableau
              <input [formControl]="name" required maxlength="100">
            </label>
            <div class="form-actions">
              <button pButton type="submit" [disabled]="name.invalid" [loading]="saving()">Créer le tableau</button>
              <button pButton type="button" severity="secondary" [outlined]="true" (click)="creating.set(false)">Annuler</button>
            </div>
          </form>
        }
        @if (boards().length) {
          <div class="workspace-grid">
            @for (item of boards(); track item.id) {
              <a class="workspace-link" [routerLink]="['/tableaux',item.id]">
                <span class="feature-icon pi pi-th-large" aria-hidden="true"></span>
                <strong>{{ item.name }}</strong>
                @if (item.description) { <span>{{ item.description }}</span> }
                <span>{{ item.widget_count }} {{ item.widget_count === 1 ? 'widget' : 'widgets' }} · {{ item.updated_at | date:'shortDate' }}</span>
              </a>
            }
          </div>
          <div class="form-actions section-space">
            @if (offset()) {
              <button pButton type="button" severity="secondary" [outlined]="true" (click)="load(offset()-20)">Précédent</button>
            }
            @if (more()) {
              <button pButton type="button" severity="secondary" [outlined]="true" (click)="load(offset()+20)">Suivant</button>
            }
          </div>
        } @else if (loading()) {
          <p role="status">Chargement des tableaux…</p>
        } @else if (!error()) {
          <div class="form-card empty-state">
            <i class="pi pi-th-large text-2xl" aria-hidden="true"></i>
            <p>Aucun tableau de bord. Créez-en un pour regrouper vos équipements.</p>
          </div>
        }
      }
    </div>
  `,
})
export class DashboardHome {
  private readonly api = inject(DashboardApi);
  private readonly router = inject(Router);
  protected readonly admin = inject(ActivatedRoute).snapshot.data['admin'] === true;
  protected readonly boards = signal<DashboardSummary[]>([]);
  protected readonly inventory = signal<DashboardInventory | null>(null);
  protected readonly offset = signal(0);
  protected readonly more = signal(false);
  protected readonly creating = signal(false);
  protected readonly loading = signal(false);
  protected readonly saving = signal(false);
  protected readonly error = signal('');
  protected readonly name = new FormControl('', {nonNullable: true, validators: [Validators.required]});

  constructor() {
    if (this.admin) this.api.inventory().subscribe({
      next: response => this.inventory.set(response),
      error: error => this.error.set(errorMessage(error, 'Statistiques indisponibles.')),
    });
    else this.load(0);
  }

  protected load(offset: number): void {
    this.error.set('');
    this.loading.set(true);
    this.api.list(offset).pipe(finalize(() => this.loading.set(false))).subscribe({
      next: items => {
        this.offset.set(offset);
        this.boards.set(items.slice(0, 20));
        this.more.set(items.length > 20);
      },
      error: error => this.error.set(errorMessage(error, 'Impossible de charger les tableaux.')),
    });
  }

  protected create(): void {
    const name = this.name.value.trim();
    if (!name || this.saving()) return;
    this.error.set('');
    this.saving.set(true);
    this.api.create(name).pipe(finalize(() => this.saving.set(false))).subscribe({
      next: board => void this.router.navigate(['/tableaux', board.id], {queryParams: {edition: 1}}),
      error: error => this.error.set(errorMessage(error, 'Impossible de créer le tableau.')),
    });
  }
}
