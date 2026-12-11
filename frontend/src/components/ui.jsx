import { useRef, useState } from "react";
import { LoaderCircle, TriangleAlert, Upload } from "lucide-react";

export function Card({ title, icon: Icon, action, className = "", children }) {
  return (
    <section className={`card ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            {Icon && <Icon className="h-4.5 w-4.5 text-indigo-300" />}
            {title}
          </h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function StatCard({ icon: Icon, label, value, hint, tone = "from-indigo-500/20 to-cyan-500/10" }) {
  return (
    <div className={`rounded-2xl border border-white/10 bg-gradient-to-br ${tone} p-4`}>
      <div className="flex items-center justify-between">
        <span className="label">{label}</span>
        {Icon && <Icon className="h-4 w-4 text-slate-400" />}
      </div>
      <div className="mt-2 text-2xl font-bold text-white">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-400">{hint}</div>}
    </div>
  );
}

export function Badge({ tone = "indigo", children }) {
  const tones = {
    indigo: "bg-indigo-500/15 text-indigo-200 ring-indigo-400/30",
    green: "bg-emerald-500/15 text-emerald-300 ring-emerald-400/30",
    red: "bg-rose-500/15 text-rose-300 ring-rose-400/30",
    amber: "bg-amber-500/15 text-amber-300 ring-amber-400/30",
    slate: "bg-white/5 text-slate-300 ring-white/10",
  };
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${tones[tone]}`}>{children}</span>;
}

export function Spinner({ label }) {
  return (
    <div className="flex items-center gap-2 text-sm text-slate-300">
      <LoaderCircle className="h-4 w-4 animate-spin text-indigo-300" /> {label}
    </div>
  );
}

export function ErrorBox({ children }) {
  if (!children) return null;
  return (
    <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
      <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" /> <span>{children}</span>
    </div>
  );
}

export function ProgressBar({ value, className = "" }) {
  return (
    <div className={`h-2 overflow-hidden rounded-full bg-white/10 ${className}`}>
      <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-cyan-400 transition-all duration-300"
           style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} />
    </div>
  );
}

export function Dropzone({ accept, hint, onFile, file, icon: Icon = Upload }) {
  const input = useRef(null);
  const [over, setOver] = useState(false);
  return (
    <div
      onClick={() => input.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); e.dataTransfer.files[0] && onFile(e.dataTransfer.files[0]); }}
      className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed px-6 py-10 text-center transition
        ${over ? "border-indigo-400 bg-indigo-500/10" : "border-white/15 hover:border-indigo-400/60 hover:bg-white/5"}`}
    >
      <input ref={input} type="file" accept={accept} hidden onChange={(e) => e.target.files[0] && onFile(e.target.files[0])} />
      <div className="rounded-full bg-indigo-500/15 p-3"><Icon className="h-6 w-6 text-indigo-300" /></div>
      {file ? (
        <div className="text-sm font-medium text-white">{file.name} <span className="text-slate-400">({(file.size / 1048576).toFixed(1)} MB)</span></div>
      ) : (
        <div className="text-sm font-medium text-white">Drop a file here or click to browse</div>
      )}
      <div className="text-xs text-slate-400">{hint}</div>
    </div>
  );
}

export function ProgressRing({ value, size = 150, stroke = 12, children }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(1, value));
  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <defs>
          <linearGradient id="ring" x1="0" x2="1">
            <stop offset="0%" stopColor="#6366f1" /><stop offset="100%" stopColor="#22d3ee" />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={r} stroke="rgba(255,255,255,0.08)" strokeWidth={stroke} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke="url(#ring)" strokeWidth={stroke} fill="none" strokeLinecap="round"
                strokeDasharray={c} strokeDashoffset={c * (1 - v)} style={{ transition: "stroke-dashoffset .4s ease" }} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">{children}</div>
    </div>
  );
}

/** Minimal Markdown renderer (headings, bullets, bold, italics) — no HTML injection. */
export function Markdown({ text }) {
  const inline = (t, k) => t.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).map((part, i) =>
    part.startsWith("**") ? <strong key={`${k}-${i}`} className="text-white">{part.slice(2, -2)}</strong>
      : part.startsWith("*") && part.length > 2 ? <em key={`${k}-${i}`}>{part.slice(1, -1)}</em> : part);
  const blocks = [];
  let list = null;
  let table = null;
  (text || "").split("\n").forEach((raw, i) => {
    const line = raw.trim();
    if (line.startsWith("|") && line.endsWith("|")) {
      const cells = line.slice(1, -1).split("|").map((c) => c.trim());
      if (cells.every((c) => /^:?-{2,}:?$/.test(c))) return; // header separator row
      if (!table) {
        table = { head: cells, rows: [] };
        blocks.push(
          <div key={`t${i}`} className="my-3 overflow-x-auto">
            <table className="table-base"><thead><tr>{cells.map((c, j) => <th key={j}>{inline(c, `h${i}${j}`)}</th>)}</tr></thead>
              <tbody>{table.rows}</tbody></table>
          </div>);
      } else {
        table.rows.push(<tr key={i}>{cells.map((c, j) => <td key={j}>{inline(c, `${i}${j}`)}</td>)}</tr>);
      }
      return;
    }
    table = null;
    const bullet = line.match(/^[-*•]\s+(.*)/) || line.match(/^\d+\.\s+(.*)/);
    if (bullet) {
      if (!list) { list = []; blocks.push(<ul key={`ul${i}`} className="my-2 list-disc space-y-1 pl-5">{list}</ul>); }
      list.push(<li key={i}>{inline(bullet[1], i)}</li>);
      return;
    }
    list = null;
    const h = line.match(/^#{1,6}\s+(.*)/);
    if (h) blocks.push(<h3 key={i} className="mt-4 mb-1 font-semibold text-white first:mt-0">{inline(h[1], i)}</h3>);
    else if (line) blocks.push(<p key={i} className="my-1.5">{inline(line, i)}</p>);
  });
  return <div className="text-sm leading-relaxed text-slate-300">{blocks}</div>;
}

export function EmptyState({ icon: Icon, title, children }) {
  return (
    <div className="flex flex-col items-center gap-2 py-10 text-center">
      {Icon && <Icon className="h-10 w-10 text-slate-600" />}
      <div className="font-medium text-slate-300">{title}</div>
      <div className="max-w-sm text-sm text-slate-500">{children}</div>
    </div>
  );
}
