import { Link } from "react-router-dom";
import { Brain, Camera, ChevronRight, Flame, History as HistoryIcon, ImageUp, Target, TrendingUp, Trophy, Video } from "lucide-react";
import { useSettings } from "../lib/settings";
import { EXERCISES, pct, scoreTone } from "../lib/format";
import { Card, EmptyState, StatCard } from "../components/ui";
import { historyStats, TrendChart, useHistory } from "./History";

const ACTIONS = [
  { to: "/live", icon: Camera, title: "Live Coach", text: "Real-time rep counting, form alerts and voice feedback from your webcam.", tone: "from-rose-500/25 to-orange-500/10" },
  { to: "/video", icon: Video, title: "Analyze a video", text: "Upload a recording to get an annotated video and a full coaching report.", tone: "from-indigo-500/25 to-sky-500/10" },
  { to: "/photo", icon: ImageUp, title: "Check a photo", text: "Recognize a pose from a single image and check its form.", tone: "from-emerald-500/25 to-cyan-500/10" },
];

const PIPELINE = ["Camera / video", "MediaPipe Pose (33 landmarks)", "11 biomechanical features", "ML classifier", "Rep counter + form check", "AI coaching"];

export default function Dashboard() {
  const { modelsInfo } = useSettings();
  const [history] = useHistory();
  const best = modelsInfo?.models?.[modelsInfo.default];
  const stats = history ? historyStats(history) : null;

  return (
    <div className="space-y-8">
      {/* Hero */}
      <section className="relative overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-br from-indigo-600/30 via-ink-900 to-cyan-600/20 p-8 md:p-10">
        <div className="absolute -top-20 -right-20 h-72 w-72 rounded-full bg-cyan-400/20 blur-3xl" />
        <div className="relative max-w-2xl">
          <div className="mb-3 inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-indigo-100 ring-1 ring-white/20">
            <Brain className="h-3.5 w-3.5" /> AI-powered exercise recognition &amp; correction
          </div>
          <h2 className="text-3xl font-extrabold leading-tight text-white md:text-4xl">
            Your personal <span className="gradient-text">AI fitness coach</span>
          </h2>
          <p className="mt-3 text-slate-300">
            Recognizes squats, push-ups, jumping jacks, pull-ups, Russian twists and biceps curls, counts every rep, spots form mistakes as they happen and tells you how to fix them.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to="/live" className="btn-primary"><Camera className="h-4 w-4" /> Start live workout</Link>
            <Link to="/video" className="btn-ghost"><Video className="h-4 w-4" /> Upload a video</Link>
          </div>
        </div>
        <div className="relative mt-8 flex flex-wrap gap-6 text-sm">
          {Object.entries(EXERCISES).map(([ex, e]) => (
            <div key={ex} className="flex items-center gap-2 text-slate-200"><span className="text-2xl">{e}</span>{ex}</div>
          ))}
        </div>
      </section>

      {/* Quick actions */}
      <div className="grid gap-4 md:grid-cols-3">
        {ACTIONS.map(({ to, icon: Icon, title, text, tone }) => (
          <Link key={to} to={to} className={`group rounded-2xl border border-white/10 bg-gradient-to-br ${tone} p-5 transition hover:-translate-y-0.5 hover:border-white/20`}>
            <div className="flex items-center justify-between">
              <div className="rounded-xl bg-white/10 p-2.5"><Icon className="h-5 w-5 text-white" /></div>
              <ChevronRight className="h-5 w-5 text-slate-400 transition group-hover:translate-x-1" />
            </div>
            <div className="mt-4 font-semibold text-white">{title}</div>
            <div className="mt-1 text-sm text-slate-300">{text}</div>
          </Link>
        ))}
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard icon={HistoryIcon} label="Sessions" value={stats ? history.length : "…"} />
        <StatCard icon={Trophy} label="Total reps" tone="from-violet-500/20 to-violet-500/5" value={stats?.totalReps ?? "…"} />
        <StatCard icon={Target} label="Avg form score" tone="from-emerald-500/20 to-emerald-500/5"
          value={<span className={scoreTone(stats?.avgForm)}>{stats?.avgForm ?? "—"}{stats?.avgForm != null && "%"}</span>} />
        <StatCard icon={Flame} label="Calories" tone="from-orange-500/20 to-rose-500/5" value={stats ? stats.kcal.toFixed(1) : "…"} hint="kcal, estimated" />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Your progress" icon={TrendingUp} className="lg:col-span-2">
          {history && history.length > 1 ? <TrendChart history={history} height={240} />
            : <EmptyState icon={TrendingUp} title="Not enough data yet">Complete at least two sessions to see your progress trend.</EmptyState>}
        </Card>
        <Card title="Active model" icon={Brain}>
          {best ? (
            <div className="space-y-3">
              <div className="text-xl font-bold text-white">{best.model}</div>
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div className="rounded-xl bg-white/5 p-3"><div className="label">Accuracy</div><div className="mt-1 text-lg font-semibold text-emerald-300">{pct(best.test_accuracy)}</div></div>
                <div className="rounded-xl bg-white/5 p-3"><div className="label">Macro F1</div><div className="mt-1 text-lg font-semibold text-sky-300">{pct(best.test_macro_f1)}</div></div>
              </div>
              <div className="text-xs text-slate-400">Trained on {best.n_samples.toLocaleString()} samples. {Object.keys(modelsInfo.models).length} models available.</div>
              <Link to="/models" className="btn-ghost w-full">Compare models <ChevronRight className="h-4 w-4" /></Link>
            </div>
          ) : <div className="text-sm text-slate-500">Loading…</div>}
        </Card>
      </div>

      <Card title="How it works" icon={Brain}>
        <div className="flex flex-wrap items-center gap-2">
          {PIPELINE.map((s, i) => (
            <div key={s} className="flex items-center gap-2">
              <div className="rounded-xl bg-white/5 px-3 py-2 text-sm text-slate-200 ring-1 ring-white/10">
                <span className="mr-1.5 text-xs font-bold text-indigo-300">{i + 1}</span>{s}
              </div>
              {i < PIPELINE.length - 1 && <ChevronRight className="h-4 w-4 text-slate-600" />}
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
