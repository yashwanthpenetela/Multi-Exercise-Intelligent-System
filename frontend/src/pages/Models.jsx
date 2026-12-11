import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Award, ChartColumnBig, Cpu, Database, Zap } from "lucide-react";
import { api } from "../lib/api";
import { useSettings } from "../lib/settings";
import { pct } from "../lib/format";
import { Badge, Card, Spinner, StatCard } from "../components/ui";

const tooltipStyle = { background: "#0c1222", border: "1px solid rgba(255,255,255,.1)", borderRadius: 12, color: "#e2e8f0" };

function ConfusionMatrix({ matrix, classes }) {
  const max = Math.max(...matrix.flat());
  return (
    <div className="overflow-x-auto">
      <div className="grid gap-1" style={{ gridTemplateColumns: `110px repeat(${classes.length}, minmax(70px, 1fr))` }}>
        <div className="text-[11px] text-slate-500">actual ↓ / predicted →</div>
        {classes.map((c) => <div key={c} className="text-center text-xs font-medium text-slate-400">{c}</div>)}
        {matrix.map((row, i) => [
          <div key={`l${i}`} className="flex items-center text-xs font-medium text-slate-400">{classes[i]}</div>,
          ...row.map((v, j) => (
            <div key={`${i}-${j}`} className="grid h-14 place-items-center rounded-lg text-sm font-semibold"
                 style={{ background: i === j ? `rgba(52,211,153,${0.15 + 0.6 * v / max})` : `rgba(251,113,133,${v ? 0.1 + 0.5 * v / max : 0.03})`,
                          color: i === j ? "#ecfdf5" : v ? "#fecdd3" : "#475569" }}>{v}</div>
          )),
        ])}
      </div>
    </div>
  );
}

function Importance({ data }) {
  const rows = Object.entries(data).map(([k, v]) => ({ name: k.replace("_Angle", "").replace("_Ground", " ground"), v })).sort((a, b) => b.v - a.v);
  return (
    <div className="h-72">
      <ResponsiveContainer>
        <BarChart data={rows} layout="vertical" margin={{ left: 20 }}>
          <CartesianGrid stroke="rgba(255,255,255,.06)" horizontal={false} />
          <XAxis type="number" stroke="#64748b" fontSize={11} />
          <YAxis type="category" dataKey="name" stroke="#94a3b8" fontSize={11} width={95} />
          <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,.04)" }} formatter={(v) => v.toFixed(4)} />
          <Bar dataKey="v" name="Importance" fill="#818cf8" radius={[0, 6, 6, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export default function Models() {
  const { setModel, model } = useSettings();
  const [info, setInfo] = useState(null);
  const [selected, setSelected] = useState(null);
  useEffect(() => { api.models().then((d) => { setInfo(d); setSelected(d.default); }); }, []);
  if (!info) return <Spinner label="Loading models…" />;

  const entries = Object.entries(info.models).sort((a, b) => b[1].test_macro_f1 - a[1].test_macro_f1);
  const best = info.models[info.default];
  const fastest = entries.reduce((a, b) => (a[1].latency_ms_per_frame < b[1].latency_ms_per_frame ? a : b));
  const chart = entries.map(([, m]) => ({
    name: m.model, Accuracy: +(m.test_accuracy * 100).toFixed(2), Precision: +(m.test_macro_precision * 100).toFixed(2),
    Recall: +(m.test_macro_recall * 100).toFixed(2), "Macro F1": +(m.test_macro_f1 * 100).toFixed(2),
  }));
  const lo = Math.floor(Math.min(...chart.flatMap((c) => [c.Accuracy, c.Precision, c.Recall, c["Macro F1"]])) - 1);
  const sel = info.models[selected];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard icon={Award} label="Best model" value={best.model} hint={`Macro F1 ${pct(best.test_macro_f1)}`} />
        <StatCard icon={ChartColumnBig} label="Best accuracy" tone="from-emerald-500/20 to-emerald-500/5" value={pct(best.test_accuracy)} hint="held-out test set" />
        <StatCard icon={Zap} label="Fastest" tone="from-amber-500/20 to-amber-500/5" value={fastest[1].model} hint={`${fastest[1].latency_ms_per_frame} ms / frame`} />
        <StatCard icon={Database} label="Dataset" tone="from-sky-500/20 to-sky-500/5" value={best.n_samples.toLocaleString()} hint={`train ${best.split.train} · val ${best.split.val} · test ${best.split.test}`} />
      </div>

      <Card title="Test-set performance" icon={ChartColumnBig}>
        <div className="h-80">
          <ResponsiveContainer>
            <BarChart data={chart} barCategoryGap="25%">
              <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
              <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
              <YAxis domain={[lo, 100]} allowDataOverflow stroke="#64748b" fontSize={12} unit="%" />
              <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,.04)" }} formatter={(v) => `${v}%`} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar isAnimationActive={false} dataKey="Accuracy" fill="#818cf8" radius={[4, 4, 0, 0]} />
              <Bar isAnimationActive={false} dataKey="Precision" fill="#22d3ee" radius={[4, 4, 0, 0]} />
              <Bar isAnimationActive={false} dataKey="Recall" fill="#f472b6" radius={[4, 4, 0, 0]} />
              <Bar isAnimationActive={false} dataKey="Macro F1" fill="#34d399" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="mt-4 overflow-x-auto">
          <table className="table-base">
            <thead><tr><th>Model</th><th className="text-right">Accuracy</th><th className="text-right">Precision</th><th className="text-right">Recall</th>
              <th className="text-right">Macro F1</th><th className="text-right">ms/frame</th><th>Hyper-parameters</th><th /></tr></thead>
            <tbody>
              {entries.map(([k, m]) => (
                <tr key={k} className={k === selected ? "bg-white/5" : ""}>
                  <td className="font-medium text-white">{m.model} {k === info.default && <Badge tone="green">best</Badge>}</td>
                  <td className="text-right">{pct(m.test_accuracy)}</td><td className="text-right">{pct(m.test_macro_precision)}</td>
                  <td className="text-right">{pct(m.test_macro_recall)}</td><td className="text-right font-semibold text-white">{pct(m.test_macro_f1)}</td>
                  <td className="text-right">{m.latency_ms_per_frame}</td>
                  <td><code className="text-xs text-slate-400">{Object.entries(m.best_params).map(([a, b]) => `${a}=${b}`).join(", ")}</code></td>
                  <td className="text-right">
                    <button className="btn-ghost whitespace-nowrap px-3 py-1.5 text-xs" onClick={() => setModel(k)} disabled={model === k}>
                      <Cpu className="h-3.5 w-3.5" /> {model === k ? "In use" : "Use"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="flex flex-wrap gap-2">
        {entries.map(([k, m]) => (
          <button key={k} onClick={() => setSelected(k)} className={k === selected ? "btn-primary" : "btn-ghost"}>{m.model}</button>
        ))}
      </div>
      {sel && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title={`${sel.model} · confusion matrix`}>
            <ConfusionMatrix matrix={sel.confusion_matrix} classes={info.classes} />
            <p className="mt-3 text-xs text-slate-500">Green diagonal = correct predictions; red = mistakes. {sel.split.test.toLocaleString()} test samples.</p>
          </Card>
          <Card title={`${sel.model} · ${selected === "random_forest" ? "feature importance" : "permutation importance"}`}>
            <Importance data={sel.feature_importance} />
          </Card>
        </div>
      )}

      <Card title="Dataset analysis" icon={Database}>
        <div className="grid gap-4 md:grid-cols-2">
          {["class_distribution", "side_distribution", "correlation_matrix", "feature_distributions"].map((f) => (
            <a key={f} href={`/reports/${f}.png`} target="_blank" rel="noreferrer" className={f === "feature_distributions" ? "md:col-span-2" : ""}>
              <img src={`/reports/${f}.png`} alt={f} className="w-full rounded-xl bg-white transition hover:opacity-90" />
            </a>
          ))}
        </div>
      </Card>
    </div>
  );
}
