import { ChangeDetectionStrategy, Component, ElementRef, afterNextRender, effect,
         inject, input, viewChild, DestroyRef } from '@angular/core';
import { init, use, type EChartsType } from 'echarts/core';
import { LineChart, GaugeChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';

import { type BindingData, type Widget } from './dashboard-types';

use([LineChart, GaugeChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer]);
const COLORS = ['#0f766e', '#3263c4', '#bb5b2c', '#6948af'];

@Component({
  selector: 'wc-widget-chart',
  template: '<div #surface class="plot" role="img" [attr.aria-label]="widget().title"></div>',
  styles: [':host {display:block;min-height:94px;flex:1;min-width:0}.plot {width:100%;height:100%;min-height:94px}'],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WidgetChart {
  readonly widget = input.required<Widget>();
  readonly readings = input.required<BindingData[]>();
  readonly surface = viewChild.required<ElementRef<HTMLDivElement>>('surface');
  private chart?: EChartsType;
  private resize?: ResizeObserver;

  constructor() {
    effect(() => this.paint(this.widget(), this.readings()));
    afterNextRender(() => {
      this.chart = init(this.surface().nativeElement, undefined, {devicePixelRatio: Math.min(2, devicePixelRatio)});
      this.resize = new ResizeObserver(() => this.chart?.resize());
      this.resize.observe(this.surface().nativeElement);
      this.paint(this.widget(), this.readings());
    });
    inject(DestroyRef).onDestroy(() => {
      this.resize?.disconnect();
      this.chart?.dispose();
    });
  }

  private paint(widget: Widget, readings: BindingData[]): void {
    if (!this.chart) return;
    const first = readings[0];
    if (widget.kind === 'GAUGE' && typeof first?.points[0]?.value === 'number') {
      this.chart.setOption({
        color: COLORS,
        animation: false,
        series: [{
          type: 'gauge', min: widget.options.minimum ?? 0, max: widget.options.maximum ?? 100,
          radius: '86%', splitNumber: 4, progress: {show: true, width: 9},
          axisLine: {lineStyle: {width: 9, color: [[1, '#dce8ef']]}},
          pointer: {width: 4}, center: ['50%', '53%'],
          axisLabel: {color: '#50647b', fontSize: 10, distance: 7},
          detail: {formatter: (n: number) => n.toLocaleString('fr-FR'),
                   fontSize: 18, color: '#14283f', offsetCenter: [0, '63%']},
          data: [{value: first.points[0].value}],
        }],
      }, true);
      return;
    }
    const series = readings.filter(item => item.available && item.points.length).map((item, index) => ({
      type: 'line', name: item.label ?? `Série ${index + 1}`, showSymbol: item.points.length === 1,
      symbolSize: 7,
      lineStyle: {width: 2}, smooth: false,
      data: [...item.points].reverse().flatMap(point => typeof point.value === 'number'
        ? [[Date.parse(point.measured_at), point.value]]
        : []),
    }));
    this.chart.setOption({
      color: COLORS, animation: false,
      tooltip: {trigger: 'axis', renderMode: 'richText'},
      legend: series.length > 1 ? {type: 'scroll', bottom: 0} : undefined,
      grid: {left: 48, right: 18, top: 12, bottom: series.length > 1 ? 53 : 30},
      xAxis: {type: 'time', axisLabel: {hideOverlap:true}},
      yAxis: {type: 'value', scale: true, splitLine: {lineStyle: {color: '#e4edf3'}}},
      series,
    }, true);
  }
}
