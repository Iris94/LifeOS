import {
  Area,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { cn } from '@/lib/utils'
import { EXPECTED_OPACITY, type ChartProps, type DonutChartProps, type XYChartProps } from './types'

const TICK = { fill: 'var(--text-muted)', fontSize: 12 }
const TOOLTIP = {
  contentStyle: {
    background: 'var(--glass-bg-strong)',
    border: '1px solid var(--edge)',
    borderRadius: 10,
    color: 'var(--text)',
    fontSize: 13,
  },
  itemStyle: { color: 'var(--text)' },
  wrapperStyle: { zIndex: 10 },
}

/** Lines and areas over time. Missing values break the line instead of
 * dropping to zero. */
function XYChart({
  type,
  data,
  xKey,
  series,
  label,
  formatX = String,
  formatTitle = formatX,
  formatValue = String,
  className,
}: XYChartProps) {
  const reducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)')
  return (
    <div className={className} role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={[...data]} margin={{ top: 8, right: 12, bottom: 0, left: -4 }}>
          <CartesianGrid stroke="var(--rule)" vertical={false} />
          <XAxis
            dataKey={xKey}
            tickFormatter={(value) => formatX(String(value))}
            tick={TICK}
            axisLine={{ stroke: 'var(--edge)' }}
            tickLine={false}
            minTickGap={24}
          />
          <YAxis
            domain={[0, 'auto']}
            allowDecimals={false}
            width={44}
            tick={TICK}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            {...TOOLTIP}
            formatter={(value, name) => [formatValue(Number(value ?? 0)), String(name)]}
            labelFormatter={(value) => formatTitle(String(value))}
            cursor={{ stroke: 'var(--track)' }}
          />
          {series.map(({ key, label: name, color }) =>
            type === 'line' ? (
              <Line
                key={key}
                type="monotone"
                dataKey={key}
                name={name}
                stroke={color}
                strokeWidth={2}
                dot={{ r: 3, fill: color }}
                activeDot={{ r: 5 }}
                isAnimationActive={!reducedMotion}
              />
            ) : (
              <Area
                key={key}
                type="monotone"
                dataKey={key}
                name={name}
                stroke={color}
                strokeWidth={2}
                fill={color}
                fillOpacity={0.16}
                isAnimationActive={!reducedMotion}
              />
            ),
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Parts of a whole, with the one number that matters in the middle. */
function DonutChart({
  slices,
  label,
  centerLabel,
  centerValue,
  formatValue = String,
  className,
}: DonutChartProps) {
  return (
    <div className={cn('relative', className)}>
      <div className="size-full" role="img" aria-label={label}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={[...slices]}
              dataKey="value"
              nameKey="label"
              innerRadius="70%"
              outerRadius="100%"
              startAngle={90}
              endAngle={-270}
              paddingAngle={slices.length > 1 ? 1.5 : 0}
              stroke="none"
              isAnimationActive={false}
            >
              {slices.map((slice) => (
                <Cell
                  key={slice.key}
                  fill={slice.color}
                  fillOpacity={slice.expected ? EXPECTED_OPACITY : 1}
                />
              ))}
            </Pie>
            <Tooltip
              {...TOOLTIP}
              formatter={(value, name) => [formatValue(Number(value ?? 0)), String(name)]}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="text-text-muted text-sm">{centerLabel}</span>
        <span className="text-text text-2xl font-semibold">{centerValue}</span>
      </div>
    </div>
  )
}

/** The recharts half of Chart, loaded on demand. */
export default function ChartCanvas(props: ChartProps) {
  return props.type === 'donut' ? <DonutChart {...props} /> : <XYChart {...props} />
}
