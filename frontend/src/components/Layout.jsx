import { Suspense, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { Bot, Camera, ChartColumnBig, Cpu, Dumbbell, History, ImageUp, LayoutDashboard, Menu, Video, Weight, X } from "lucide-react";
import { useSettings } from "../lib/settings";
import { Spinner } from "./ui";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/live", label: "Live Coach", icon: Camera, badge: "LIVE" },
  { to: "/video", label: "Video Analysis", icon: Video },
  { to: "/photo", label: "Photo Check", icon: ImageUp },
  { to: "/models", label: "Models", icon: ChartColumnBig },
  { to: "/history", label: "History", icon: History },
  { to: "/settings", label: "AI Coach Setup", icon: Bot },
];

const TITLES = {
  "/": "Dashboard", "/live": "Live Coach", "/video": "Video Analysis",
  "/photo": "Photo Check", "/models": "Model Comparison", "/history": "Workout History", "/settings": "AI Coach Setup",
};

function Sidebar({ onNavigate }) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-5 py-6">
        <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 shadow-lg shadow-indigo-500/30">
          <Dumbbell className="h-5 w-5 text-white" />
        </div>
        <div>
          <div className="text-lg font-bold text-white">FitVision</div>
          <div className="text-[11px] text-slate-400">Multi-Exercise Intelligent System</div>
        </div>
      </div>
      <nav className="flex-1 space-y-1 px-3">
        {NAV.map(({ to, label, icon: Icon, end, badge }) => (
          <NavLink key={to} to={to} end={end} onClick={onNavigate}
            className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition
              ${isActive ? "bg-gradient-to-r from-indigo-500/25 to-cyan-500/10 text-white ring-1 ring-indigo-400/30"
                         : "text-slate-400 hover:bg-white/5 hover:text-slate-200"}`}>
            <Icon className="h-4.5 w-4.5" />
            <span className="flex-1">{label}</span>
            {badge && <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-bold text-rose-300">{badge}</span>}
          </NavLink>
        ))}
      </nav>
      <div className="m-3 rounded-xl border border-white/10 bg-white/5 p-3 text-[11px] leading-relaxed text-slate-400">
        VNR VJIET · Dept. of CSE<br />Major Project · General fitness guidance only, not medical advice.
      </div>
    </div>
  );
}

function TopBar({ onMenu }) {
  const { modelsInfo, model, setModel, weight, setWeight } = useSettings();
  const { pathname } = useLocation();
  const models = Object.entries(modelsInfo?.models || {});
  const [ai, setAi] = useState(null);
  useEffect(() => { api.aiStatus().then((s) => setAi(s.active)).catch(() => {}); }, [pathname]);
  return (
    <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-white/10 bg-ink-950/80 px-4 py-3 backdrop-blur md:px-8">
      <button className="btn-ghost px-2.5 lg:hidden" onClick={onMenu} aria-label="Menu"><Menu className="h-5 w-5" /></button>
      <h1 className="flex-1 text-lg font-semibold text-white">{TITLES[pathname] ?? "FitVision"}</h1>
      {ai && (
        <Link to="/settings" title="AI coaching provider" className={`hidden items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium ring-1 md:flex ${ai === "Built-in rules" ? "bg-amber-500/10 text-amber-300 ring-amber-400/30" : "bg-emerald-500/10 text-emerald-300 ring-emerald-400/30"}`}>
          <Bot className="h-3.5 w-3.5" /> {ai === "Built-in rules" ? "Add free AI key" : `AI: ${ai}`}
        </Link>
      )}
      <label className="hidden items-center gap-2 sm:flex">
        <Cpu className="h-4 w-4 text-slate-400" />
        <select className="input py-1.5" value={model} onChange={(e) => setModel(e.target.value)} title="Classifier">
          {models.map(([k, m]) => (
            <option key={k} value={k}>{m.model} · {(m.test_accuracy * 100).toFixed(2)}%{k === modelsInfo.default ? " ★" : ""}</option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2" title="Body weight, used for the calorie estimate">
        <Weight className="h-4 w-4 text-slate-400" />
        <input className="input w-20 py-1.5" type="number" min="20" max="300" value={weight}
               onChange={(e) => setWeight(e.target.value)} />
        <span className="text-xs text-slate-400">kg</span>
      </label>
    </header>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const { modelsError } = useSettings();
  return (
    <div className="flex min-h-full">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 border-r border-white/10 bg-ink-900/60 backdrop-blur lg:block">
        <Sidebar />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 border-r border-white/10 bg-ink-900">
            <button className="absolute top-5 right-3 text-slate-400" onClick={() => setOpen(false)}><X className="h-5 w-5" /></button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onMenu={() => setOpen(true)} />
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 md:p-8">
          {modelsError && (
            <div className="mb-6 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
              Backend problem: {modelsError}. Start it with <code>python app.py</code>.
            </div>
          )}
          <Suspense fallback={<Spinner label="Loading…" />}><Outlet /></Suspense>
        </main>
      </div>
    </div>
  );
}
