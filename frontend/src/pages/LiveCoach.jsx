import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, Camera, CircleCheck, FlipHorizontal2, Gauge, Play, Square, Target, Timer, TriangleAlert, Volume2, VolumeX } from "lucide-react";
import { api } from "../lib/api";
import { useSettings } from "../lib/settings";
import { resetSpeech, speak } from "../lib/speech";
import { EXERCISE_EMOJI, fmtSeconds } from "../lib/format";
import { Badge, Card, ErrorBox, ProgressBar, ProgressRing, Spinner } from "../components/ui";
import SessionResults from "../components/SessionResults";

const JOINTS = {
  left: { Shoulder_Angle: 11, Elbow_Angle: 13, Hip_Angle: 23, Knee_Angle: 25, Ankle_Angle: 27 },
  right: { Shoulder_Angle: 12, Elbow_Angle: 14, Hip_Angle: 24, Knee_Angle: 26, Ankle_Angle: 28 },
};
const TIPS = {
  Squats: "Keep your chest up and push your knees out over your toes.",
  "Push Ups": "Keep a straight line from shoulders to heels; lower until elbows reach 90°.",
  "Jumping Jacks": "Fully straighten your arms overhead on every rep.",
  "Pull Ups": "Start from a dead hang with straight arms and pull until your chin clears the bar.",
  "Russian Twists": "Lean back about 45°, keep your chest up and touch the floor beside each hip.",
  "Biceps Curls": "Keep your elbows pinned to your sides and lower the weight all the way down.",
  Unknown: "This movement isn't one of the 6 supported exercises, so it isn't counted. Keep your whole body in frame.",
};

export default function LiveCoach() {
  const { model, weight, voice, setVoice } = useSettings();
  const videoRef = useRef(null);
  const overlayRef = useRef(null);
  const captureRef = useRef(document.createElement("canvas"));
  const streamRef = useRef(null);
  const sessionRef = useRef(null);
  const runningRef = useRef(false);
  const connectionsRef = useRef([]);
  const mirrorRef = useRef(true);
  const voiceRef = useRef(voice);
  const goalRef = useRef({ target: 10, announced: false });
  const fpsRef = useRef([]);

  const [phase, setPhase] = useState("idle"); // idle | countdown | running | finishing
  const [count, setCount] = useState(null);
  const [frame, setFrame] = useState(null);
  const [elapsed, setElapsed] = useState(0);
  const [fps, setFps] = useState(0);
  const [mirror, setMirror] = useState(true);
  const [target, setTarget] = useState(10);
  const [repPop, setRepPop] = useState(null);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => { mirrorRef.current = mirror; }, [mirror]);
  useEffect(() => { voiceRef.current = voice; }, [voice]);
  useEffect(() => { goalRef.current.target = Number(target) || 0; }, [target]);

  // Session timer
  useEffect(() => {
    if (phase !== "running") return;
    const started = Date.now() - elapsed * 1000;
    const id = setInterval(() => setElapsed((Date.now() - started) / 1000), 250);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase]);

  const draw = useCallback((r) => {
    const canvas = overlayRef.current, video = videoRef.current;
    if (!canvas || !video) return;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const lm = r.landmarks || [];
    if (!lm.length) return;
    const W = canvas.width, H = canvas.height, vis = (p) => p && p[2] > 0.5;
    const bad = r.errors?.length > 0;

    ctx.lineCap = "round";
    ctx.lineWidth = Math.max(3, W / 180);
    ctx.strokeStyle = bad ? "#fb7185" : "#34d399";
    ctx.shadowColor = bad ? "#fb7185" : "#34d399";
    ctx.shadowBlur = 12;
    for (const [a, b] of connectionsRef.current) {
      if (!vis(lm[a]) || !vis(lm[b])) continue;
      ctx.beginPath(); ctx.moveTo(lm[a][0] * W, lm[a][1] * H); ctx.lineTo(lm[b][0] * W, lm[b][1] * H); ctx.stroke();
    }
    ctx.shadowBlur = 0;
    ctx.fillStyle = "#fff";
    for (const p of lm.slice(11)) {
      if (!vis(p)) continue;
      ctx.beginPath(); ctx.arc(p[0] * W, p[1] * H, Math.max(3, W / 170), 0, Math.PI * 2); ctx.fill();
    }

    // Joint angle labels on the tracked side (text is un-mirrored so it stays readable).
    if (r.angles && r.side) {
      ctx.font = `600 ${Math.max(12, W / 55)}px Inter, system-ui, sans-serif`;
      for (const [name, idx] of Object.entries(JOINTS[r.side])) {
        const p = lm[idx];
        if (!vis(p)) continue;
        const x = p[0] * W + 10, y = p[1] * H - 10, text = `${Math.round(r.angles[name])}°`;
        ctx.save();
        if (mirrorRef.current) { ctx.translate(x, y); ctx.scale(-1, 1); ctx.translate(-x, -y); }
        const w = ctx.measureText(text).width;
        ctx.fillStyle = "rgba(7,11,22,.75)";
        ctx.fillRect(x - 4, y - W / 55, w + 8, W / 55 + 6);
        ctx.fillStyle = "#e0e7ff";
        ctx.fillText(text, x, y);
        ctx.restore();
      }
    }
  }, []);

  const handleResult = useCallback((r) => {
    setFrame(r);
    draw(r);
    const now = performance.now();
    fpsRef.current = [...fpsRef.current.filter((t) => now - t < 2000), now];
    setFps(fpsRef.current.length / 2);

    if (r.rep_completed) {
      setRepPop({ n: r.rep_completed.number, ok: !r.rep_completed.errors.length, key: now });
      speak(String(r.rep_completed.number), { key: "rep", gapMs: 0, enabled: voiceRef.current });
      const goal = goalRef.current;
      if (goal.target && !goal.announced && r.reps >= goal.target) {
        goal.announced = true;
        setTimeout(() => speak(`Goal reached! ${goal.target} ${r.exercise}.`, { key: "goal", gapMs: 0, enabled: voiceRef.current }), 600);
      }
    }
    for (const c of r.cues || []) speak(c.cue, { key: c.error, gapMs: 6000, enabled: voiceRef.current });
    if (r.partial_rep) {
      setRepPop({ n: "↓", ok: false, key: now, text: r.partial_rep.cue });
      speak(r.partial_rep.cue, { key: r.partial_rep.error, gapMs: 4000, enabled: voiceRef.current });
    }
  }, [draw]);

  const loop = useCallback(async () => {
    const video = videoRef.current, cap = captureRef.current;
    while (runningRef.current) {
      if (!video || video.readyState < 2) { await new Promise((r) => setTimeout(r, 100)); continue; }
      const scale = Math.min(1, 640 / video.videoWidth);
      cap.width = Math.round(video.videoWidth * scale);
      cap.height = Math.round(video.videoHeight * scale);
      cap.getContext("2d").drawImage(video, 0, 0, cap.width, cap.height);
      const blob = await new Promise((r) => cap.toBlob(r, "image/jpeg", 0.75));
      try {
        const r = await api.liveFrame(sessionRef.current, blob);
        if (runningRef.current) handleResult(r);
      } catch (e) {
        if (runningRef.current) { setError(e.message); runningRef.current = false; stopCamera(); setPhase("idle"); }
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [handleResult]);

  function stopCamera() {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    overlayRef.current?.getContext("2d").clearRect(0, 0, 99999, 99999);
  }

  async function start() {
    setError(null); setReport(null); setFrame(null); setElapsed(0); setFps(0);
    goalRef.current.announced = false;
    resetSpeech();
    try {
      streamRef.current = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
    } catch (e) {
      setError(`Could not open the camera (${e.message}). Allow camera access in your browser settings.`);
      return;
    }
    videoRef.current.srcObject = streamRef.current;
    await videoRef.current.play();

    setPhase("countdown");
    for (const n of [3, 2, 1]) {
      setCount(n);
      speak(String(n), { key: "count", gapMs: 0, enabled: voiceRef.current });
      await new Promise((r) => setTimeout(r, 1000));
    }
    setCount(null);
    try {
      const s = await api.liveStart({ model, weight });
      sessionRef.current = s.session_id;
      connectionsRef.current = s.connections;
    } catch (e) {
      setError(e.message); stopCamera(); setPhase("idle"); return;
    }
    speak("Go!", { key: "go", gapMs: 0, enabled: voiceRef.current });
    runningRef.current = true;
    setPhase("running");
    loop();
  }

  async function stop() {
    runningRef.current = false;
    stopCamera();
    const sid = sessionRef.current;
    sessionRef.current = null;
    if (!sid) { setPhase("idle"); return; }
    setPhase("finishing");
    try {
      const data = await api.liveStop(sid);
      setReport(data);
      speak(`Workout complete. ${data.summary.total_repetitions} reps.`, { key: "end", gapMs: 0, enabled: voiceRef.current });
    } catch (e) { setError(e.message); }
    setPhase("idle");
  }

  // Release the camera and server session when leaving the page.
  useEffect(() => () => {
    runningRef.current = false;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    if (sessionRef.current) api.liveStop(sessionRef.current).catch(() => {});
  }, []);

  const active = phase === "running" || phase === "countdown";
  const reps = frame?.reps ?? 0;
  const allReps = Object.entries(frame?.all_reps || {}).filter(([, n]) => n > 0);

  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-3">
        {/* Camera stage */}
        <div className="card p-3 xl:col-span-2">
          <div className="relative aspect-video overflow-hidden rounded-xl bg-black">
            <video ref={videoRef} playsInline muted className={`absolute inset-0 h-full w-full object-contain ${mirror ? "-scale-x-100" : ""}`} />
            <canvas ref={overlayRef} className={`absolute inset-0 h-full w-full object-contain ${mirror ? "-scale-x-100" : ""}`} />

            {phase === "idle" && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 bg-gradient-to-br from-ink-900 to-ink-950 text-center">
                <div className="rounded-full bg-indigo-500/15 p-5 ring-1 ring-indigo-400/30"><Camera className="h-10 w-10 text-indigo-300" /></div>
                <div>
                  <div className="text-lg font-semibold text-white">Real-time AI coach</div>
                  <div className="mt-1 max-w-md text-sm text-slate-400">Stand 2–3 m from the camera with your whole body in view.
                    Side view for squats &amp; push-ups, front view for jumping jacks.</div>
                </div>
              </div>
            )}
            {count && <div key={count} className="count-in absolute inset-0 grid place-items-center text-9xl font-black text-white drop-shadow-2xl">{count}</div>}
            {repPop && !repPop.text && <div key={repPop.key} className={`rep-pop pointer-events-none absolute top-1/2 left-1/2 text-8xl font-black drop-shadow-2xl ${repPop.ok ? "text-emerald-300" : "text-rose-300"}`}>{repPop.n}</div>}
            {repPop?.text && <div key={repPop.key} className="rep-pop pointer-events-none absolute top-1/2 left-1/2 max-w-[80%] rounded-2xl bg-amber-500/90 px-6 py-4 text-center text-xl font-bold text-black shadow-2xl">⚠ {repPop.text}</div>}
            {phase === "running" && frame?.cues?.length > 0 && (
              <div className="absolute inset-x-4 bottom-4 space-y-2">
                {frame.cues.map((c) => (
                  <div key={c.error} className="rounded-xl bg-rose-600/90 px-4 py-2.5 text-sm text-white shadow-xl backdrop-blur">
                    <b>{c.error}:</b> {c.cue}
                  </div>
                ))}
              </div>
            )}
            {phase === "finishing" && <div className="absolute inset-0 grid place-items-center bg-black/60"><Spinner label="Generating your report…" /></div>}

            {phase === "running" && (
              <>
                <div className="absolute top-3 left-3 flex items-center gap-2 rounded-full bg-black/60 px-3 py-1.5 text-xs font-semibold text-white backdrop-blur">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-rose-500" /> LIVE · {fmtSeconds(elapsed)}
                </div>
                <div className="absolute top-3 right-3 rounded-full bg-black/60 px-3 py-1.5 text-xs text-slate-300 backdrop-blur">{fps.toFixed(1)} fps</div>
                {frame && !frame.pose && (
                  <div className="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-full bg-amber-500/90 px-4 py-2 text-sm font-medium text-black">
                    Step into view — no person detected
                  </div>
                )}
              </>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3 p-3">
            {!active ? (
              <button className="btn-primary" onClick={start} disabled={phase === "finishing" || !model}><Play className="h-4 w-4" /> Start workout</button>
            ) : (
              <button className="btn-danger" onClick={stop} disabled={phase !== "running"}><Square className="h-4 w-4" /> Stop &amp; get report</button>
            )}
            <label className="flex items-center gap-2 text-sm text-slate-300">
              <Target className="h-4 w-4 text-slate-400" /> Target
              <input type="number" min="0" max="500" className="input w-20 py-1.5" value={target} onChange={(e) => setTarget(e.target.value)} />
              reps
            </label>
            <div className="ml-auto flex gap-2">
              <button className="btn-ghost px-3" onClick={() => setVoice(!voice)} title="Voice feedback">
                {voice ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />} <span className="hidden sm:inline">Voice</span>
              </button>
              <button className={`btn-ghost px-3 ${mirror ? "ring-1 ring-indigo-400/40" : ""}`} onClick={() => setMirror(!mirror)} title="Mirror view">
                <FlipHorizontal2 className="h-4 w-4" /> <span className="hidden sm:inline">Mirror</span>
              </button>
            </div>
          </div>
          <div className="px-3 pb-2"><ErrorBox>{error}</ErrorBox></div>
        </div>

        {/* HUD */}
        <div className="space-y-6">
          <Card>
            <div className="flex items-center justify-between">
              <span className="label">Detected exercise</span>
              {frame?.pose && <span className="flex gap-1.5"><Badge tone="slate">{frame.posture === "horizontal" ? "↔ horizontal" : frame.posture === "upright" ? "↕ upright" : "↗ transition"}</Badge>{frame.legs_visible === false && <Badge tone="slate">legs out of frame</Badge>}{frame.exercise !== "Unknown" && <Badge>{Math.round(frame.confidence * 100)}% sure</Badge>}</span>}
            </div>
            <div className="mt-1 text-2xl font-bold text-white">
              {frame?.pose ? <>{EXERCISE_EMOJI[frame.exercise]} {frame.exercise}</> : <span className="text-slate-500">Waiting…</span>}
            </div>
            <ProgressBar value={frame?.confidence ?? 0} className="mt-3" />

            <div className="mt-6 flex items-center justify-center">
              <ProgressRing value={target ? reps / target : 0} size={170}>
                <div className="text-5xl font-black text-white">{reps}</div>
                <div className="text-xs text-slate-400">{target ? `of ${target} reps` : "reps"}</div>
              </ProgressRing>
            </div>

            <div className="mt-5 min-h-10 space-y-2">
              {frame?.pose && (frame.cues?.length ? frame.cues.map((c) => (
                <div key={c.error} className="rounded-xl bg-rose-500/15 px-3 py-2 text-sm ring-1 ring-rose-400/30">
                  <div className="flex items-center gap-2 font-semibold text-rose-200"><TriangleAlert className="h-4 w-4" /> {c.error}</div>
                  <div className="mt-0.5 pl-6 text-rose-100/80">{c.cue}</div>
                </div>
              )) : (
                <div className="flex items-center gap-2 rounded-xl bg-emerald-500/10 px-3 py-2 text-sm font-medium text-emerald-300 ring-1 ring-emerald-400/20">
                  <CircleCheck className="h-4 w-4" /> Good form
                </div>
              ))}
            </div>
          </Card>

          <Card title="Joint angles" icon={Gauge}>
            <div className="space-y-2.5">
              {Object.entries(frame?.angles || { Shoulder_Angle: 0, Elbow_Angle: 0, Hip_Angle: 0, Knee_Angle: 0, Ankle_Angle: 0 }).map(([k, v]) => (
                <div key={k} className="grid grid-cols-[70px_1fr_44px] items-center gap-3 text-sm">
                  <span className="text-slate-400">{k.replace("_Angle", "")}</span>
                  <ProgressBar value={v / 180} />
                  <span className="text-right font-semibold text-white tabular-nums">{Math.round(v)}°</span>
                </div>
              ))}
            </div>
          </Card>

          <Card title="This session" icon={Activity}>
            <div className="flex items-center gap-2 text-sm text-slate-300"><Timer className="h-4 w-4 text-slate-400" /> {fmtSeconds(elapsed)}</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {allReps.length ? allReps.map(([ex, n]) => <Badge key={ex} tone="slate">{EXERCISE_EMOJI[ex]} {ex}: <b className="text-white">{n}</b></Badge>)
                : <span className="text-sm text-slate-500">No reps yet</span>}
            </div>
            {frame?.pose && TIPS[frame.exercise] && (
              <div className="mt-4 rounded-xl bg-indigo-500/10 px-3 py-2 text-sm text-indigo-200 ring-1 ring-indigo-400/20">💡 {TIPS[frame.exercise]}</div>
            )}
          </Card>
        </div>
      </div>

      {report && <SessionResults summary={report.summary} coaching={report.coaching} title="Live workout report" />}
    </div>
  );
}
