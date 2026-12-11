// Existing Recharts charts, restyled. Data, dataKeys, domains and null handling are unchanged.
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { axisTick, color, tooltipStyle } from "../design/tokens";
import { labelDate, num, pct } from "../lib/format";
import type { History, Metric, Profile } from "../types";

const axisLabel = (value: string, angle = 0) => ({
  value,
  angle,
  position: angle ? ("insideLeft" as const) : ("insideBottom" as const),
  offset: angle ? 14 : -4,
  style: { fill: color.ink2, fontSize: 12, textAnchor: "middle" as const },
});

export function ReadinessChart({
  data,
  baseline,
}: {
  data: { report_date: string; readiness: number | null }[];
  baseline?: number | null;
}) {
  return (
    <div className="chart" role="img" aria-label="Readiness over time, scale 0 to 10">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 12, right: 16, left: 4, bottom: 14 }}>
          <defs>
            <linearGradient id="readinessFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color.seriesFill} stopOpacity={0.22} />
              <stop offset="100%" stopColor={color.seriesFill} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke={color.grid} vertical={false} />
          <XAxis
            dataKey="report_date"
            tickFormatter={labelDate}
            tick={axisTick}
            minTickGap={38}
            axisLine={false}
            tickLine={false}
            label={axisLabel("Report date (MM-DD)")}
          />
          <YAxis
            domain={[0, 10]}
            ticks={[0, 2, 4, 6, 8, 10]}
            tick={axisTick}
            axisLine={false}
            tickLine={false}
            width={44}
            label={axisLabel("Readiness / 10", -90)}
          />
          <Tooltip contentStyle={tooltipStyle} formatter={(v) => [num(Number(v), 1), "Readiness / 10"]} />
          {baseline != null && (
            <ReferenceLine
              y={baseline}
              stroke={color.baseline}
              strokeDasharray="5 5"
              strokeWidth={1.5}
              label={{ value: `Baseline ${num(baseline, 1)}`, position: "insideTopRight", fill: color.baseline, fontSize: 12 }}
            />
          )}
          <Area
            type="linear"
            dataKey="readiness"
            stroke={color.series}
            fill="url(#readinessFill)"
            strokeWidth={2}
            connectNulls={false}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function LoadChart({ data }: { data: History[] }) {
  return (
    <div className="chart" role="img" aria-label="Recorded training load by day">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ left: 8, right: 10, bottom: 14 }}>
          <CartesianGrid stroke={color.grid} vertical={false} />
          <XAxis
            dataKey="report_date"
            tickFormatter={labelDate}
            minTickGap={35}
            tick={axisTick}
            label={axisLabel("Date (MM-DD)")}
          />
          <YAxis tick={axisTick} width={52} label={axisLabel("RPE × min", -90)} />
          <Tooltip contentStyle={tooltipStyle} />
          <Bar dataKey="load" fill={color.load} radius={[3, 3, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function ProbabilityHistoryChart({ data }: { data: Profile["risk_history"] }) {
  return (
    <div className="chart" role="img" aria-label="Model probability history at past cutoffs">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ left: 8, right: 10, bottom: 14 }}>
          <CartesianGrid stroke={color.grid} vertical={false} />
          <XAxis
            dataKey="as_of"
            tickFormatter={labelDate}
            minTickGap={35}
            tick={axisTick}
            label={axisLabel("Cutoff date (MM-DD)")}
          />
          <YAxis
            domain={[0, 1]}
            tickFormatter={(v) => pct(v)}
            tick={axisTick}
            width={52}
            label={axisLabel("Probability", -90)}
          />
          <Tooltip contentStyle={tooltipStyle} formatter={(v) => pct(Number(v), 1)} />
          <Line
            dataKey="probability"
            stroke={color.probability}
            strokeWidth={2}
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export const curveAxes: Record<string, { x: string; y: string; xKey: string; yKey: string }> = {
  calibration: { x: "Mean predicted probability", y: "Observed event fraction", xKey: "predicted", yKey: "observed" },
  roc: { x: "False positive rate", y: "True positive rate", xKey: "fpr", yKey: "tpr" },
  pr: { x: "Recall", y: "Precision", xKey: "recall", yKey: "precision" },
};
export const curveData = (m: Metric, kind: string): Record<string, number>[] =>
  kind === "calibration" ? m.calibration_bins : kind === "roc" ? m.roc : m.pr;

export function MetricChart({ m, kind }: { m: Metric; kind: string }) {
  const a = curveAxes[kind];
  return (
    <div className="chart" role="img" aria-label={`${a.y} versus ${a.x}`}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={curveData(m, kind)} margin={{ left: 8, right: 16, top: 10, bottom: 18 }}>
          <CartesianGrid stroke={color.grid} />
          <XAxis
            type="number"
            dataKey={a.xKey}
            domain={[0, 1]}
            tick={axisTick}
            label={axisLabel(a.x)}
          />
          <YAxis domain={[0, 1]} tick={axisTick} width={48} label={axisLabel(a.y, -90)} />
          <Tooltip contentStyle={tooltipStyle} />
          {kind !== "pr" && (
            <ReferenceLine
              segment={[
                { x: 0, y: 0 },
                { x: 1, y: 1 },
              ]}
              stroke={color.reference}
              strokeDasharray="4 4"
            />
          )}
          {kind === "pr" && (
            <ReferenceLine
              y={m.prevalence}
              stroke={color.reference}
              strokeDasharray="4 4"
              label={{ value: `Prevalence ${pct(m.prevalence, 1)}`, position: "insideBottomLeft", fill: color.ink2, fontSize: 12 }}
            />
          )}
          <Line
            dataKey={a.yKey}
            stroke={color.series}
            dot={kind === "calibration" ? { r: 4, fill: color.series } : false}
            strokeWidth={2}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
