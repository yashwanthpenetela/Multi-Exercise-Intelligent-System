import { useState } from "react";
import { CircleCheck, Gauge, ImageUp, ScanLine, TriangleAlert } from "lucide-react";
import { api } from "../lib/api";
import { useSettings } from "../lib/settings";
import { EXERCISE_COLORS, EXERCISE_EMOJI } from "../lib/format";
import { Badge, Card, Dropzone, EmptyState, ErrorBox, ProgressBar, Spinner } from "../components/ui";

export default function PhotoCheck() {
  const { model, weight } = useSettings();
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  function choose(f) {
    setFile(f); setResult(null); setError(null);
    setPreview(URL.createObjectURL(f));
  }

  async function analyze() {
    setBusy(true); setError(null);
    try { setResult(await api.analyzeImage(file, { model, weight })); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  const probs = Object.entries(result?.probabilities || {}).sort((a, b) => b[1] - a[1]);

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title="Check a pose from a photo" icon={ImageUp}>
        <Dropzone accept="image/*" file={file} onFile={choose} icon={ImageUp}
                  hint="JPG, PNG, WEBP · one person, whole body visible" />
        <div className="mt-4 flex items-center gap-4">
          <button className="btn-primary" disabled={!file || busy || !model} onClick={analyze}><ScanLine className="h-4 w-4" /> Analyze photo</button>
          {busy && <Spinner label="Analyzing…" />}
        </div>
        <div className="mt-4"><ErrorBox>{error}</ErrorBox></div>
        {(result?.image || preview) && (
          <img src={result?.image || preview} alt="Pose" className="mt-5 max-h-[60vh] w-full rounded-xl bg-black object-contain" />
        )}
      </Card>

      <div className="space-y-6">
        {!result ? (
          <Card><EmptyState icon={ScanLine} title="No photo analyzed yet">
            The model recognizes the exercise pose and checks its form. Reps can only be counted from video or the live camera.
          </EmptyState></Card>
        ) : !result.pose ? (
          <Card><EmptyState icon={TriangleAlert} title="No person detected">Use a photo where the whole body is clearly visible.</EmptyState></Card>
        ) : (
          <>
            <Card>
              <div className="flex items-center justify-between"><span className="label">Detected pose</span><Badge>{result.model}</Badge></div>
              <div className="mt-1 text-3xl font-bold text-white">{EXERCISE_EMOJI[result.exercise]} {result.exercise}</div>
              <div className="mt-5 space-y-3">
                {probs.map(([k, v]) => (
                  <div key={k} className="grid grid-cols-[120px_1fr_56px] items-center gap-3 text-sm">
                    <span className="text-slate-300">{k}</span>
                    <div className="h-2.5 overflow-hidden rounded-full bg-white/10">
                      <div className="h-full rounded-full" style={{ width: `${v * 100}%`, background: EXERCISE_COLORS[k] }} />
                    </div>
                    <span className="text-right font-semibold text-white tabular-nums">{(v * 100).toFixed(1)}%</span>
                  </div>
                ))}
              </div>
            </Card>
            <Card title="Form check" icon={CircleCheck}>
              {result.cues?.length ? result.cues.map((c) => (
                <div key={c.error} className="mb-2 rounded-xl bg-rose-500/15 px-3 py-2 text-sm ring-1 ring-rose-400/30">
                  <div className="flex items-center gap-2 font-semibold text-rose-200"><TriangleAlert className="h-4 w-4" /> {c.error}</div>
                  <div className="mt-0.5 pl-6 text-slate-300">{c.cue}</div>
                </div>
              )) : (
                <div className="flex items-center gap-2 rounded-xl bg-emerald-500/10 px-3 py-2 text-sm text-emerald-300 ring-1 ring-emerald-400/20">
                  <CircleCheck className="h-4 w-4" /> No form errors detected
                </div>
              )}
            </Card>
            <Card title="Joint angles" icon={Gauge} action={<Badge tone="slate">{result.side} side</Badge>}>
              <div className="space-y-2.5">
                {Object.entries(result.angles).map(([k, v]) => (
                  <div key={k} className="grid grid-cols-[70px_1fr_44px] items-center gap-3 text-sm">
                    <span className="text-slate-400">{k.replace("_Angle", "")}</span>
                    <ProgressBar value={v / 180} />
                    <span className="text-right font-semibold text-white tabular-nums">{Math.round(v)}°</span>
                  </div>
                ))}
              </div>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}
