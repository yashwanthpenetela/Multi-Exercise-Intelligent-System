import { useEffect, useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Flame, History as HistoryIcon, Target, Trash2, TrendingUp, Trophy } from "lucide-react";
import { api } from "../lib/api";
import { EXERCISE_EMOJI, fmtSeconds, scoreTone } from "../lib/format";
import { Badge, Card, EmptyState, Spinner, StatCard } from "../components/ui";

const tooltipStyle = { background: "#0c1222", border: "1px solid rgba(255,255,255,.1)", borderRadius: 12, color: "#e2e8f0" };

export function useHistory() {
  const [history, setHistory] = useState(null);
  const reload = () => api.history().then((d) => setHistory(d.history)).catch(() => setHistory([]));
  useEffect(() => { reload(); }, []);
  return [history, reload];
}

export function historyStats(history) {
  const totalReps = history.reduce((a, h) => a + (h.total_repetitions || 0), 0);
  const kcal = history.reduce((a, h) => a + (h.calories || 0), 0);
  const scored = history.filter((h) => h.form_score != null);
  const avgForm = scored.length ? Math.round(scored.reduce((a, h) => a + h.form_score, 0) / scored.length) : null;
  return { totalReps, kcal, avgForm };
}

export function TrendChart({ history, height = 260 }) {
  const data = [...history].reverse().map((h, i) => ({
    name: `#${i + 1}`, date: h.timestamp.replace("T", " "), Reps: h.total_repetitions, "Form score": h.form_score,
  }));
  return (
    <div style={{ height }}>
      <ResponsiveContainer>
        <AreaChart data={data}>
          <defs>
            <linearGradient id="gReps" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#818cf8" stopOpacity={0.5} /><stop offset="100%" stopColor="#818cf8" stopOpacity={0} /></linearGradient>
            <linearGradient id="gForm" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#34d399" stopOpacity={0.4} /><stop offset="100%" stopColor="#34d399" stopOpacity={0} /></linearGradient>
          </defs>
          <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
          <XAxis dataKey="name" stroke="#64748b" fontSize={12} />
          <YAxis yAxisId="r" stroke="#64748b" fontSize={12} />
          <YAxis yAxisId="f" orientation="right" domain={[0, 100]} unit="%" stroke="#64748b" fontSize={12} />
          <Tooltip contentStyle={tooltipStyle} labelFormatter={(_, p) => p?.[0]?.payload.date} />
          <Area yAxisId="r" type="monotone" dataKey="Reps" stroke="#818cf8" fill="url(#gReps)" strokeWidth={2} />
          <Area yAxisId="f" type="monotone" dataKey="Form score" stroke="#34d399" fill="url(#gForm)" strokeWidth={2} connectNulls />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export default function HistoryPage() {
  const [history, reload] = useHistory();
  if (!history) return <Spinner label="Loading history…" />;
  const { totalReps, kcal, avgForm } = historyStats(history);

  async function clear() {
    if (!window.confirm("Delete all workout history?")) return;
    await api.clearHistory();
    reload();
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard icon={HistoryIcon} label="Sessions" value={history.length} />
        <StatCard icon={Trophy} label="Total reps" tone="from-violet-500/20 to-violet-500/5" value={totalReps} />
        <StatCard icon={Target} label="Avg form score" tone="from-emerald-500/20 to-emerald-500/5" value={<span className={scoreTone(avgForm)}>{avgForm ?? "—"}{avgForm != null && "%"}</span>} />
        <StatCard icon={Flame} label="Calories" tone="from-orange-500/20 to-rose-500/5" value={kcal.toFixed(1)} hint="kcal, estimated" />
      </div>

      {history.length > 1 && <Card title="Progress over time" icon={TrendingUp}><TrendChart history={history} /></Card>}

      <Card title="All sessions" icon={HistoryIcon} action={history.length > 0 && <button className="btn-danger py-1.5" onClick={clear}><Trash2 className="h-4 w-4" /> Clear</button>}>
        {history.length ? (
          <div className="overflow-x-auto">
            <table className="table-base">
              <thead><tr><th>Date</th><th>Mode</th><th>Exercises</th><th className="text-right">Reps</th><th className="text-right">Form</th>
                <th className="text-right">kcal</th><th className="text-right">Duration</th><th>Model</th></tr></thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id}>
                    <td className="whitespace-nowrap text-slate-300">{new Date(h.timestamp).toLocaleString()}</td>
                    <td><Badge tone={h.mode === "live" ? "red" : "indigo"}>{h.mode}</Badge></td>
                    <td>{Object.entries(h.repetitions).map(([ex, n]) => <span key={ex} className="mr-2 whitespace-nowrap">{EXERCISE_EMOJI[ex]} {ex} × {n}</span>)}
                      {!Object.keys(h.repetitions).length && <span className="text-slate-500">—</span>}</td>
                    <td className="text-right font-semibold text-white">{h.total_repetitions}</td>
                    <td className={`text-right font-semibold ${scoreTone(h.form_score)}`}>{h.form_score ?? "—"}{h.form_score != null && "%"}</td>
                    <td className="text-right">{h.calories ?? "—"}</td>
                    <td className="text-right">{fmtSeconds(h.duration_seconds)}</td>
                    <td className="text-xs text-slate-400">{h.model}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <EmptyState icon={HistoryIcon} title="No sessions yet">Analyze a video or train with the live coach — every session is saved here.</EmptyState>}
      </Card>
    </div>
  );
}
