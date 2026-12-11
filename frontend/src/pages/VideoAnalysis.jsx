import { useState } from "react";
import { FileVideo, Sparkles, Video } from "lucide-react";
import { api } from "../lib/api";
import { useSettings } from "../lib/settings";
import { Card, Dropzone, ErrorBox, ProgressBar, Spinner } from "../components/ui";
import SessionResults from "../components/SessionResults";

const STEPS = ["Detecting body landmarks", "Calculating joint angles", "Classifying exercises", "Counting reps & checking form", "Writing coaching report"];

export default function VideoAnalysis() {
  const { model, weight } = useSettings();
  const [file, setFile] = useState(null);
  const [upload, setUpload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  async function analyze() {
    if (!file) return;
    setBusy(true); setError(null); setResult(null); setUpload(0); setStep(0);
    const timer = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 2500);
    try {
      setResult(await api.analyzeVideo(file, { model, weight }, setUpload));
    } catch (e) {
      setError(e.message);
    } finally {
      clearInterval(timer);
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Upload a workout video" icon={FileVideo} className="lg:col-span-3">
          <Dropzone accept=".mp4,.mov,.avi,.mkv" file={file} onFile={(f) => { setFile(f); setResult(null); }} icon={Video}
                    hint="MP4, MOV, AVI or MKV · up to 200 MB · 6 exercises · keep your whole body in frame" />
          <div className="mt-4 flex flex-wrap items-center gap-4">
            <button className="btn-primary" disabled={!file || busy || !model} onClick={analyze}>
              <Sparkles className="h-4 w-4" /> Analyze workout
            </button>
            {busy && upload < 1 && <div className="flex min-w-48 flex-1 items-center gap-3 text-sm text-slate-400">Uploading <ProgressBar value={upload} className="flex-1" /> {Math.round(upload * 100)}%</div>}
            {busy && upload >= 1 && <Spinner label={`${STEPS[step]}…`} />}
          </div>
          <div className="mt-4"><ErrorBox>{error}</ErrorBox></div>
        </Card>

        <Card title="Tips for best results" icon={Sparkles} className="lg:col-span-2">
          <ul className="space-y-3 text-sm text-slate-300">
            <li>📐 <b className="text-white">Side view</b> for squats and push-ups; front view for jumping jacks.</li>
            <li>🧍 Keep your <b className="text-white">whole body</b> — head to feet — in the frame.</li>
            <li>💡 Use good, even lighting and a plain background.</li>
            <li>📱 Keep the camera still (on a stand or against a wall).</li>
            <li>🔁 Do full movements so every repetition can be counted.</li>
          </ul>
        </Card>
      </div>

      {result && (
        <>
          <Card title="Annotated video" icon={Video}>
            <video src={`${result.video_url}?t=${Date.now()}`} controls playsInline className="mx-auto max-h-[70vh] w-full rounded-xl bg-black" />
          </Card>
          <SessionResults summary={result.summary} coaching={result.coaching} title="Video workout report" />
        </>
      )}
    </div>
  );
}
