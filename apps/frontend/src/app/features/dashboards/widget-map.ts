import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, afterNextRender,
         effect, inject, input, signal, viewChild } from '@angular/core';
import { circleMarker, geoJSON, latLngBounds, map, polyline,
         type CircleMarker, type Map, type Polyline } from 'leaflet/dist/leaflet-src.esm.js';
import { type GeoJsonObject } from 'geojson';

import { type Position } from './dashboard-types';

let land: Promise<GeoJsonObject> | undefined;

function baseMap(): Promise<GeoJsonObject> {
  return land ??= fetch('/maps/natural-earth-land.geojson').then(async response => {
    if (!response.ok) throw new Error('Fond géographique indisponible.');
    return response.json() as Promise<GeoJsonObject>;
  }).catch(error => {
    land = undefined;
    throw error;
  });
}

@Component({
  selector: 'wc-widget-map',
  template: `
    <div #surface class="map" role="region" aria-label="Carte de la dernière position"></div>
    @if (error()) { <p class="muted text-xs">Fond géographique indisponible.</p> }
  `,
  styles: [
    ':host {display:flex;flex:1;min-height:94px;flex-direction:column;isolation:isolate}',
    '.map {flex:1;min-height:94px;background:#e2eef4;border-radius:.45rem;z-index:0}',
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WidgetMap {
  readonly points = input.required<Position[]>();
  readonly surface = viewChild.required<ElementRef<HTMLDivElement>>('surface');
  protected readonly error = signal(false);
  private map?: Map;
  private marker?: CircleMarker;
  private history?: Polyline;
  private resize?: ResizeObserver;
  private previous = '';

  constructor() {
    effect(() => this.display(this.points()));
    afterNextRender(() => {
      const canvas = map(this.surface().nativeElement, {minZoom: 1, maxZoom: 10, scrollWheelZoom: false});
      this.map = canvas;
      canvas.attributionControl.setPrefix(false).addAttribution('Fond mondial · Natural Earth');
      this.resize = new ResizeObserver(() => this.map?.invalidateSize({pan:false}));
      this.resize.observe(this.surface().nativeElement);
      this.display(this.points());
      void baseMap().then(data => {
        if (this.map === canvas) {
          geoJSON(data, {interactive:false, style:{weight:1,color:'#8aa7b1',fillColor:'#edf1e5',fillOpacity:1}})
            .addTo(canvas).bringToBack();
        }
      }).catch(() => this.error.set(true));
    });
    inject(DestroyRef).onDestroy(() => {
      this.resize?.disconnect();
      this.map?.remove();
      this.map = undefined;
    });
  }

  private display(points: Position[]): void {
    if (!this.map || !points.length) return;
    const trail = points.map(point => [point.lat, point.lon] as [number, number]);
    const coordinate = trail[0];
    const signature = JSON.stringify(trail);
    if (signature === this.previous) return;
    this.previous = signature;
    if (!this.marker) {
      this.map.setView(coordinate, 5);
      this.history = polyline(trail, {color:'#167e78',weight:3,opacity:.7}).addTo(this.map);
      this.marker = circleMarker(coordinate, {radius:7,color:'#fff',weight:2,fillColor:'#0e766e',fillOpacity:1}).addTo(this.map);
    } else {
      this.marker.setLatLng(coordinate);
      this.history?.setLatLngs(trail);
    }
    if (trail.length > 1) this.map.fitBounds(latLngBounds(trail), {padding:[16,16],maxZoom:8});
    else this.map.panTo(coordinate, {animate:false});
  }
}
