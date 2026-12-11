// Browser text-to-speech with per-message throttling.
const lastSpoken = {};

export function speak(text, { key = text, gapMs = 4000, enabled = true } = {}) {
  if (!enabled || typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const now = Date.now();
  if (lastSpoken[key] && now - lastSpoken[key] < gapMs) return;
  lastSpoken[key] = now;
  const u = new SpeechSynthesisUtterance(text);
  u.rate = 1.1;
  window.speechSynthesis.speak(u);
}

export function resetSpeech() {
  for (const k of Object.keys(lastSpoken)) delete lastSpoken[k];
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}
