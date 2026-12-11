export const pct = (v, digits = 2) => (v == null ? "—" : `${(v * 100).toFixed(digits)}%`);

export const scoreTone = (s) =>
  s == null ? "text-slate-400" : s >= 80 ? "text-emerald-400" : s >= 50 ? "text-amber-400" : "text-rose-400";

export const fmtSeconds = (s) => {
  if (s == null) return "—";
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return m ? `${m}m ${sec.toString().padStart(2, "0")}s` : `${sec}s`;
};

export const EXERCISE_COLORS = {
  Squats: "#818cf8",
  "Push Ups": "#22d3ee",
  "Jumping Jacks": "#f472b6",
  "Pull Ups": "#34d399",
  "Russian Twists": "#fbbf24",
  "Biceps Curls": "#fb923c",
  Unknown: "#64748b",
};

/** Supported exercises (Unknown is not an exercise, so it is kept out of this list). */
export const EXERCISES = {
  Squats: "🦵", "Push Ups": "💪", "Jumping Jacks": "🤸",
  "Pull Ups": "🧗", "Russian Twists": "🌀", "Biceps Curls": "🏋️",
};

export const EXERCISE_EMOJI = { ...EXERCISES, Unknown: "❓" };

/** Build a Markdown report from a session summary and coaching text, for download. */
export function buildReport(summary, coaching, title = "Workout report") {
  const lines = [`# ${title}`, "", `- Date: ${new Date().toLocaleString()}`, `- Model: ${summary.model}`,
    `- Duration: ${summary.duration_seconds}s`, `- Total reps: ${summary.total_repetitions}`,
    `- Form score: ${summary.form_score ?? "—"}%`, `- Estimated calories: ${summary.calories} kcal`, "",
    "## Per exercise", "", "| Exercise | Reps | Good reps | Form score | s/rep | kcal |", "|---|---|---|---|---|---|"];
  for (const [ex, s] of Object.entries(summary.exercise_stats || {})) {
    lines.push(`| ${ex} | ${s.reps} | ${s.good_reps} | ${s.form_score ?? "—"}% | ${s.avg_rep_seconds ?? "—"} | ${s.calories} |`);
  }
  lines.push("", "## Form errors", "");
  const errs = Object.entries(summary.form_errors || {}).flatMap(([ex, e]) => Object.entries(e).map(([n, c]) => `- ${ex}: ${n} (${c}×) — ${summary.form_cues?.[n] ?? ""}`));
  lines.push(...(errs.length ? errs : ["- None"]), "", "## Rep log", "", "| # | Exercise | Start | Duration | Errors |", "|---|---|---|---|---|");
  (summary.rep_log || []).forEach((r, i) => lines.push(`| ${i + 1} | ${r.exercise} #${r.number} | ${r.start}s | ${r.duration}s | ${r.errors.join(", ") || "—"} |`));
  lines.push("", `## Coaching (${coaching?.provider ?? ""})`, "", coaching?.report ?? "");
  return lines.join("\n");
}

export function downloadText(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  a.click();
  URL.revokeObjectURL(url);
}
