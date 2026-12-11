import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Bot, CircleCheck, Clock, Download, Flame, ListOrdered, Target, TriangleAlert, Trophy } from "lucide-react";
import { Badge, Card, EmptyState, Markdown, StatCard } from "./ui";
import { buildReport, downloadText, EXERCISE_EMOJI, fmtSeconds, scoreTone } from "../lib/format";

const tooltipStyle = { background: "#0c1222", border: "1px solid rgba(255,255,255,.1)", borderRadius: 12, color: "#e2e8f0" };

export default function SessionResults({ summary, coaching, title = "Workout report" }) {
  const stats = Object.entries(summary.exercise_stats || {});
  const reps = summary.rep_log || [];
  const cues = summary.form_cues || {};
  const errors = Object.entries(summary.form_errors || {}).flatMap(([ex, e]) => Object.entries(e).map(([name, n]) => ({ ex, name, n }))).sort((a, b) => b.n - a.n);
  const poseRate = summary.frames_total ? Math.round((100 * summary.frames_with_pose) / summary.frames_total) : 0;
  const chartData = reps.map((r, i) => ({ name: `${i + 1}`, duration: r.duration, ok: !r.errors.length, label: `${r.exercise} #${r.number}`, errors: r.errors }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <h2 className="text-xl font-bold text-white">Session results</h2>
          <Badge>{summary.model}</Badge>
        </div>
        <button className="btn-ghost no-print"
          onClick={() => downloadText(`fitvision-report-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.md`, buildReport(summary, coaching, title))}>
          <Download className="h-4 w-4" /> Download report
        </button>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        <StatCard icon={Trophy} label="Total reps" value={summary.total_repetitions}
          hint={Object.values(summary.partial_reps || {}).reduce((a, b) => a + b, 0) ? `+ ${Object.values(summary.partial_reps).reduce((a, b) => a + b, 0)} incomplete` : undefined} />
        <StatCard icon={Target} label="Form score" tone="from-emerald-500/20 to-emerald-500/5"
          value={<span className={scoreTone(summary.form_score)}>{summary.form_score ?? "—"}{summary.form_score != null && "%"}</span>}
          hint="reps with no errors" />
        <StatCard icon={Flame} label="Calories" tone="from-orange-500/20 to-rose-500/5" value={summary.calories ?? 0} hint="kcal, estimated" />
        <StatCard icon={Clock} label="Duration" tone="from-sky-500/20 to-sky-500/5" value={fmtSeconds(summary.duration_seconds)} />
        <StatCard icon={CircleCheck} label="Pose detected" tone="from-violet-500/20 to-violet-500/5" value={`${poseRate}%`} hint="of frames" />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Per exercise" icon={ListOrdered} className="lg:col-span-3">
          {stats.length ? (
            <div className="overflow-x-auto">
              <table className="table-base">
                <thead><tr><th>Exercise</th><th className="text-right">Reps</th><th className="text-right">Good</th>
                  <th className="text-right">Partial</th><th className="text-right">Form</th><th className="text-right">s / rep</th><th className="text-right">Active</th><th className="text-right">kcal</th></tr></thead>
                <tbody>
                  {stats.map(([ex, s]) => (
                    <tr key={ex}>
                      <td className="font-medium text-white">{EXERCISE_EMOJI[ex]} {ex}</td>
                      <td className="text-right">{s.reps}</td>
                      <td className="text-right">{s.good_reps}</td>
                      <td className={`text-right ${s.partial_reps ? "text-amber-300" : ""}`}>{s.partial_reps ?? 0}</td>
                      <td className={`text-right font-semibold ${scoreTone(s.form_score)}`}>{s.form_score ?? "—"}{s.form_score != null && "%"}</td>
                      <td className="text-right">{s.avg_rep_seconds ?? "—"}</td>
                      <td className="text-right">{fmtSeconds(s.active_seconds)}</td>
                      <td className="text-right">{s.calories}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <EmptyState title="No supported exercise detected">Make sure your whole body is visible.</EmptyState>}
        </Card>

        <Card title="Form corrections" icon={TriangleAlert} className="lg:col-span-2">
          {errors.length ? (
            <ul className="space-y-2">
              {errors.map((e) => (
                <li key={e.ex + e.name} className="rounded-xl bg-rose-500/10 px-3 py-2 ring-1 ring-rose-400/20">
                  <div className="flex items-center justify-between gap-2">
                    <span><span className="font-medium text-rose-200">{e.name}</span><span className="text-xs text-slate-400"> · {e.ex}</span></span>
                    <Badge tone="red">{e.n}×</Badge>
                  </div>
                  {cues[e.name] && <div className="mt-1 text-sm text-slate-300">💡 {cues[e.name]}</div>}
                </li>
              ))}
            </ul>
          ) : (
            <div className="flex items-center gap-2 rounded-xl bg-emerald-500/10 px-3 py-3 text-sm text-emerald-300 ring-1 ring-emerald-400/20">
              <CircleCheck className="h-4 w-4" /> No form errors detected — great job!
            </div>
          )}
        </Card>
      </div>

      <Card title="Rep-by-rep breakdown" icon={Clock}
        action={<div className="flex gap-3 text-xs text-slate-400"><span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-sm bg-emerald-400" />Good form</span><span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-sm bg-rose-400" />Form error</span></div>}>
        {reps.length ? (
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={chartData}>
                  <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
                  <XAxis dataKey="name" stroke="#64748b" fontSize={12} label={{ value: "Rep", position: "insideBottom", offset: -2, fill: "#64748b", fontSize: 12 }} />
                  <YAxis stroke="#64748b" fontSize={12} unit="s" />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,.04)" }}
                    formatter={(v, _n, p) => [`${v}s${p.payload.errors.length ? ` · ${p.payload.errors.join(", ")}` : ""}`, p.payload.label]} labelFormatter={() => ""} />
                  <Bar dataKey="duration" radius={[6, 6, 0, 0]}>
                    {chartData.map((d) => <Cell key={d.name} fill={d.ok ? "#34d399" : "#fb7185"} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="max-h-64 overflow-y-auto">
              <table className="table-base">
                <thead><tr><th>#</th><th>Exercise</th><th className="text-right">Start</th><th className="text-right">Time</th><th>Form</th></tr></thead>
                <tbody>
                  {reps.map((r, i) => (
                    <tr key={i}>
                      <td className="text-slate-400">{i + 1}</td>
                      <td>{r.exercise} #{r.number}</td>
                      <td className="text-right">{r.start}s</td>
                      <td className="text-right">{r.duration}s</td>
                      <td>{r.errors.length ? r.errors.map((e) => <Badge key={e} tone="red">{e}</Badge>) : <Badge tone="green">Good</Badge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : <EmptyState title="No completed repetitions">Complete full movements so reps can be counted.</EmptyState>}
      </Card>

      <Card title="AI coaching report" icon={Bot} action={<Badge tone={coaching?.provider === "Built-in rules" ? "amber" : "green"}>{coaching?.provider}{coaching?.model ? ` · ${coaching.model}` : ""}</Badge>}>
        <Markdown text={coaching?.report} />
      </Card>
    </div>
  );
}
