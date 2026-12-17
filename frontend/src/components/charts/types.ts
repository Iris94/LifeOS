/** Part of a whole: one slice of a donut and one row of its SliceList. */
export interface Slice {
  key: string
  label: string
  value: number
  color: string
  /** Not happened yet: drawn at half opacity. */
  expected?: boolean
  /** Small text after the label, when the label does not already say it. */
  tag?: string
}

export interface ChartSeries {
  /** Field of the data rows this series reads. */
  key: string
  label: string
  color: string
}

interface ChartBase {
  /** What the chart shows, for screen readers. */
  label: string
  formatValue?: (value: number) => string
  /** Size of the plot; every type has a sensible default. */
  className?: string
}

export interface XYChartProps<TRow extends object = object> extends ChartBase {
  type: 'line' | 'area'
  data: readonly TRow[]
  /** Field of the data rows on the x axis. */
  xKey: string
  series: readonly ChartSeries[]
  formatX?: (value: string) => string
  /** Title of the tooltip; defaults to the x axis text. */
  formatTitle?: (value: string) => string
}

export interface DonutChartProps extends ChartBase {
  type: 'donut'
  slices: readonly Slice[]
  centerLabel: string
  centerValue: string
}

export type ChartProps = XYChartProps | DonutChartProps

export const EXPECTED_OPACITY = 0.5
