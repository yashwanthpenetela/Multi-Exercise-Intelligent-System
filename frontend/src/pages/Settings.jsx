import { useEffect, useState } from "react";
import { Bot, CircleCheck, ExternalLink, KeyRound, RefreshCw, ShieldCheck, Trash2, TriangleAlert } from "lucide-react";
import { api } from "../lib/api";
import { Badge, Card, ErrorBox, Spinner } from "../components/ui";

const GUIDES = {
  groq: {
    blurb: "Very fast open models (Llama, GPT-OSS, Qwen). Free tier, no credit card.",
    steps: ["Open console.groq.com/keys and sign in with Google or GitHub.", "Click “Create API Key”, give it a name, and copy the key (starts with gsk_).", "Paste it below and click Save & test."],
  },
  gemini: {
    blurb: "Google’s Gemini Flash models. Free tier with a Google account, no credit card.",
    steps: ["Open aistudio.google.com/apikey and sign in with your Google account.", "Click “Create API key” and copy it (starts with AIza).", "Paste it below and click Save & test."],
  },
};

function ProviderCard({ id, status, onChange }) {
  const s = status[id];
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [test, setTest] = useState(null);

  async function run(kind, fn) {
    setBusy(kind); setError(null);
    try {
      const r = await fn();
      if (r.test) setTest(r.test);
      if (kind === "remove") setTest(null);
      onChange(r.status);
      setKey("");
    } catch (e) { setError(e.message); }
    finally { setBusy(null); }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-lg font-semibold text-white">
            {s.name} {id === "groq" ? <Badge>Primary</Badge> : <Badge tone="slate">Fallback</Badge>}
          </div>
          <p className="mt-1 text-sm text-slate-400">{GUIDES[id].blurb}</p>
        </div>
        {s.configured
          ? <Badge tone="green"><CircleCheck className="h-3.5 w-3.5" /> Connected · {s.key_hint}</Badge>
          : <Badge tone="slate">Not connected</Badge>}
      </div>

      <ol className="mt-4 space-y-1.5 text-sm text-slate-300">
        {GUIDES[id].steps.map((step, i) => (
          <li key={i} className="flex gap-2"><span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-indigo-500/20 text-xs font-bold text-indigo-200">{i + 1}</span>{step}</li>
        ))}
      </ol>
      <a href={s.signup_url} target="_blank" rel="noreferrer" className="btn-ghost mt-4 inline-flex">
        <ExternalLink className="h-4 w-4" /> Get a free {s.name} key
      </a>

      <div className="mt-4 flex flex-wrap gap-2">
        <input type="password" className="input min-w-64 flex-1" placeholder={s.configured ? "Paste a new key to replace the saved one" : "Paste your API key"}
               value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off" spellCheck={false} />
        <button className="btn-primary" disabled={!key.trim() || busy} onClick={() => run("save", () => api.aiSaveKey(id, key))}>
          <KeyRound className="h-4 w-4" /> Save &amp; test
        </button>
        {s.configured && <>
          <button className="btn-ghost" disabled={!!busy} onClick={() => run("test", () => api.aiTest(id))}><RefreshCw className="h-4 w-4" /> Test</button>
          <button className="btn-danger" disabled={!!busy} onClick={() => run("remove", () => api.aiRemoveKey(id))}><Trash2 className="h-4 w-4" /> Remove</button>
        </>}
      </div>

      <div className="mt-4 space-y-3">
        {busy && <Spinner label={busy === "remove" ? "Removing…" : "Checking the key with the provider…"} />}
        <ErrorBox>{error}</ErrorBox>
        {!error && s.last_error && <ErrorBox>Last request failed: {s.last_error}</ErrorBox>}
        {test && (
          <div className="rounded-xl bg-emerald-500/10 p-4 text-sm ring-1 ring-emerald-400/20">
            <div className="flex items-center gap-2 font-semibold text-emerald-300"><CircleCheck className="h-4 w-4" /> Working: {test.model} ({test.seconds}s)</div>
            <div className="mt-1 text-slate-300">“{test.reply}”</div>
          </div>
        )}
        {s.model && !test && <div className="text-xs text-slate-500">Model in use: <code>{s.model}</code></div>}
      </div>
    </Card>
  );
}

export default function Settings() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { api.aiStatus().then(setStatus).catch((e) => setError(e.message)); }, []);
  if (error) return <ErrorBox>{error}</ErrorBox>;
  if (!status) return <Spinner label="Loading…" />;

  return (
    <div className="space-y-6">
      <Card>
        <div className="flex flex-wrap items-center gap-4">
          <div className="rounded-2xl bg-gradient-to-br from-indigo-500 to-cyan-400 p-3"><Bot className="h-6 w-6 text-white" /></div>
          <div className="flex-1">
            <div className="text-lg font-semibold text-white">AI coaching</div>
            <div className="text-sm text-slate-400">
              After each workout, an AI model turns your reps, form errors and corrections into a personal coaching report.
              Both providers below are <b className="text-slate-200">free</b>. Add one (or both — the second is used if the first is busy).
            </div>
          </div>
          <div className="text-right">
            <div className="label">Currently using</div>
            <div className={`text-lg font-bold ${status.active === "Built-in rules" ? "text-amber-300" : "text-emerald-300"}`}>{status.active}</div>
          </div>
        </div>
        {status.active === "Built-in rules" && (
          <div className="mt-4 flex items-start gap-2 rounded-xl bg-amber-500/10 px-4 py-3 text-sm text-amber-200 ring-1 ring-amber-400/20">
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" /> No AI key yet — reports use built-in rules. Add a free key below for personalised AI coaching.
          </div>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <ProviderCard id="groq" status={status} onChange={setStatus} />
        <ProviderCard id="gemini" status={status} onChange={setStatus} />
      </div>

      <Card title="Privacy" icon={ShieldCheck}>
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-400">
          <li>Keys are stored only in the <code>.env</code> file in your project folder on this computer, and are never shown again in full.</li>
          <li>Only the workout <b className="text-slate-300">numbers</b> (reps, errors, scores) are sent to the AI provider — never your video or camera images.</li>
          <li>The app picks the best free model your key can use automatically, so it keeps working when providers retire models.</li>
        </ul>
      </Card>
    </div>
  );
}
