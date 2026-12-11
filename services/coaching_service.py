"""Coaching service: turns the session summary into a coaching report.

Providers (both have free tiers that need no credit card):
  * Groq          — https://console.groq.com/keys          (primary)
  * Google Gemini — https://aistudio.google.com/apikey     (fallback)
If neither key is set, or both fail (e.g. a free-tier rate limit), a rule-based report
is produced so the app always works.

Free-tier model line-ups change often, so models are not hard-coded: the service asks
each provider which models the key can use and picks the best available one
(override with GROQ_MODEL / GEMINI_MODEL in .env).
"""
import json
import logging
import re
import threading
import time

import requests
from dotenv import set_key

import config
from services.form_detector import cue

log = logging.getLogger(__name__)

GROQ_BASE = "https://api.groq.com/openai/v1"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"

GROQ_PREFERRED = [
    "openai/gpt-oss-120b", "llama-3.3-70b-versatile", "meta-llama/llama-4-maverick-17b-128e-instruct",
    "openai/gpt-oss-20b", "qwen/qwen3-32b", "meta-llama/llama-4-scout-17b-16e-instruct", "llama-3.1-8b-instant",
]
GROQ_EXCLUDE = ("whisper", "guard", "tts", "playai", "orpheus", "distil", "compound", "safeguard")
GEMINI_EXCLUDE = ("embedding", "image", "tts", "live", "audio", "native", "computer", "robotics", "aqa", "veo", "imagen")

SYSTEM_PROMPT = (
    "You are a certified fitness coach. You receive the measured results of a workout analysis. "
    "Write a short report in Markdown with exactly three sections:\n"
    "## Overall Performance\n## Form Corrections\n## Improvement Tips\n"
    "Use ONLY the exercises, repetition counts, partial reps, form errors, form score (% of reps with "
    "no errors), rep durations and calorie estimate given. For every form error, explain briefly why it "
    "matters and how to fix it, using the provided correction cue. Do not invent measurements, exercises "
    "or errors that are not in the data. If there are no form errors, say so and praise the user. "
    "Use short bullet points (no tables). Keep it under 250 words. This is general fitness guidance, "
    "not medical advice."
)

PROVIDERS = {
    "groq": {"name": "Groq", "env_key": "GROQ_API_KEY", "env_model": "GROQ_MODEL",
             "signup": "https://console.groq.com/keys"},
    "gemini": {"name": "Google Gemini", "env_key": "GEMINI_API_KEY", "env_model": "GEMINI_MODEL",
               "signup": "https://aistudio.google.com/apikey"},
}


class ProviderError(RuntimeError):
    pass


def _check(resp):
    if resp.status_code in (401, 403):
        raise ProviderError("The API key was rejected (invalid or revoked).")
    if resp.status_code == 429:
        raise ProviderError("Free-tier rate limit reached; try again in a minute.")
    if resp.status_code >= 400:
        try:
            msg = resp.json().get("error", {})
            msg = msg.get("message") if isinstance(msg, dict) else msg
        except ValueError:
            msg = resp.text[:200]
        raise ProviderError(f"HTTP {resp.status_code}: {msg}")
    return resp.json()


def _mask(key):
    return f"{key[:4]}…{key[-4:]}" if key and len(key) > 10 else ("set" if key else "")


class CoachingService:
    def __init__(self):
        self._models = {}      # provider -> (model id, resolved_at)
        self._errors = {}      # provider -> last error message
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ key / model management
    @staticmethod
    def key(provider):
        return getattr(config, PROVIDERS[provider]["env_key"], "") or ""

    @property
    def providers(self):
        """Configured providers in priority order, as (name, provider_id)."""
        return [(PROVIDERS[p]["name"], p) for p in ("groq", "gemini") if self.key(p)]

    def list_models(self, provider, api_key=None):
        api_key = api_key or self.key(provider)
        timeout = config.LLM_TIMEOUT_SECONDS
        if provider == "groq":
            data = _check(requests.get(f"{GROQ_BASE}/models", headers={"Authorization": f"Bearer {api_key}"},
                                       timeout=timeout))
            return [m["id"] for m in data.get("data", []) if m.get("active", True)
                    and not any(x in m["id"].lower() for x in GROQ_EXCLUDE)]
        data = _check(requests.get(f"{GEMINI_BASE}/models", params={"pageSize": 1000},
                                   headers={"x-goog-api-key": api_key}, timeout=timeout))
        return [m["name"].removeprefix("models/") for m in data.get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])
                and m["name"].removeprefix("models/").startswith("gemini")
                and not any(x in m["name"].lower() for x in GEMINI_EXCLUDE)]

    @staticmethod
    def _pick(provider, available):
        override = getattr(config, PROVIDERS[provider]["env_model"], "")
        if override and override in available:
            return override
        if provider == "groq":
            for m in GROQ_PREFERRED:
                if m in available:
                    return m
            return available[0] if available else None
        if "gemini-flash-latest" in available:
            return "gemini-flash-latest"

        def rank(name):
            v = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
            version = float(v.group(1)) if v else 0.0
            unstable = any(x in name for x in ("preview", "exp"))
            tier = 2 if "flash" in name and "lite" not in name else 1 if "flash" in name else 0
            return (not unstable, tier, version)
        return max(available, key=rank) if available else None

    def model(self, provider, refresh=False):
        with self._lock:
            cached = self._models.get(provider)
            if cached and not refresh and time.time() - cached[1] < 3600:
                return cached[0]
        chosen = self._pick(provider, self.list_models(provider))
        if not chosen:
            raise ProviderError("No suitable text model is available for this key.")
        with self._lock:
            self._models[provider] = (chosen, time.time())
        return chosen

    def save_key(self, provider, api_key):
        """Verify a key with the provider, then store it in .env and use it immediately."""
        api_key = (api_key or "").strip()
        if not api_key:
            raise ProviderError("Paste an API key first.")
        available = self.list_models(provider, api_key)  # raises if the key is invalid
        if not self._pick(provider, available):
            raise ProviderError("The key works, but no suitable text model is available for it.")
        env_path = config.BASE_DIR / ".env"
        env_path.touch(exist_ok=True)
        set_key(str(env_path), PROVIDERS[provider]["env_key"], api_key)
        setattr(config, PROVIDERS[provider]["env_key"], api_key)
        with self._lock:
            self._models.pop(provider, None)
            self._errors.pop(provider, None)

    def remove_key(self, provider):
        env_path = config.BASE_DIR / ".env"
        if env_path.exists():
            set_key(str(env_path), PROVIDERS[provider]["env_key"], "")
        setattr(config, PROVIDERS[provider]["env_key"], "")
        with self._lock:
            self._models.pop(provider, None)
            self._errors.pop(provider, None)

    def status(self):
        out = {}
        for p, info in PROVIDERS.items():
            out[p] = {
                "name": info["name"],
                "configured": bool(self.key(p)),
                "key_hint": _mask(self.key(p)),
                "model": (self._models.get(p) or (None,))[0],
                "last_error": self._errors.get(p),
                "signup_url": info["signup"],
            }
        active = self.providers
        out["active"] = active[0][0] if active else "Built-in rules"
        return out

    def test(self, provider):
        t0 = time.perf_counter()
        model = self.model(provider, refresh=True)
        text = self._call(provider, model, "Reply with one short motivational sentence for someone starting a workout.",
                          system="You are a friendly fitness coach.")
        return {"provider": PROVIDERS[provider]["name"], "model": model, "reply": text.strip(),
                "seconds": round(time.perf_counter() - t0, 2)}

    # ------------------------------------------------------------------ generation
    def generate(self, summary):
        """Return {"provider": str, "model": str|None, "report": markdown str}."""
        compact = {k: summary.get(k) for k in (
            "duration_seconds", "repetitions", "partial_reps", "form_errors", "form_cues",
            "form_score", "exercise_stats", "calories")}
        user_prompt = "Workout analysis data:\n" + json.dumps(compact, indent=2)
        for name, provider in self.providers:
            try:
                model = self.model(provider)
                try:
                    text = self._call(provider, model, user_prompt)
                except ProviderError as exc:
                    if "404" not in str(exc) and "not found" not in str(exc).lower():
                        raise
                    model = self.model(provider, refresh=True)  # model retired: pick another
                    text = self._call(provider, model, user_prompt)
                if text and text.strip():
                    self._errors.pop(provider, None)
                    return {"provider": name, "model": model, "report": text.strip()}
            except Exception as exc:  # fall through to the next provider
                self._errors[provider] = str(exc)
                log.warning("%s coaching request failed: %s", name, exc)
        return {"provider": "Built-in rules", "model": None, "report": self._fallback(summary)}

    def _call(self, provider, model, user_prompt, system=SYSTEM_PROMPT):
        timeout = config.LLM_TIMEOUT_SECONDS
        if provider == "groq":
            data = _check(requests.post(
                f"{GROQ_BASE}/chat/completions",
                headers={"Authorization": f"Bearer {self.key('groq')}"},
                json={"model": model, "temperature": 0.4, "max_tokens": 900,
                      "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_prompt}]},
                timeout=timeout))
            return data["choices"][0]["message"].get("content") or ""
        data = _check(requests.post(
            f"{GEMINI_BASE}/models/{model}:generateContent",
            headers={"x-goog-api-key": self.key("gemini")},
            json={"systemInstruction": {"parts": [{"text": system}]},
                  "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                  "generationConfig": {"temperature": 0.4, "maxOutputTokens": 1200}},
            timeout=timeout))
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError("Gemini returned no answer.")
        return "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))

    # ------------------------------------------------------------------ offline fallback
    @staticmethod
    def _fallback(summary):
        reps = summary.get("repetitions", {})
        errors = summary.get("form_errors", {})
        stats = summary.get("exercise_stats", {})
        partials = summary.get("partial_reps", {})
        lines = ["## Overall Performance"]
        if not reps:
            lines.append("No supported exercise was detected. Make sure your whole body is visible.")
        for ex, n in reps.items():
            s = stats.get(ex, {})
            extra = []
            if s.get("form_score") is not None:
                extra.append(f"form score {s['form_score']}%")
            if s.get("avg_rep_seconds"):
                extra.append(f"{s['avg_rep_seconds']} s per rep")
            if partials.get(ex):
                extra.append(f"{partials[ex]} incomplete rep{'s' if partials[ex] != 1 else ''}")
            lines.append(f"- **{ex}**: {n} repetition{'s' if n != 1 else ''} completed"
                         + (f" ({', '.join(extra)})." if extra else "."))
        if summary.get("calories"):
            lines.append(f"- Estimated energy used: about {summary['calories']} kcal.")

        lines.append("\n## Form Corrections")
        any_err = False
        for ex, errs in errors.items():
            for err, count in sorted(errs.items(), key=lambda kv: -kv[1]):
                any_err = True
                lines.append(f"- **{ex}: {err}** ({count}×): {cue(err)}")
        if not any_err:
            lines.append("- No form errors were detected. Excellent technique, keep it up!")

        lines.append("\n## Improvement Tips")
        lines.append("- Move in a controlled tempo and use the full range of motion on every rep.")
        lines.append("- Film with your whole body in frame and good lighting for the most accurate feedback.")
        lines.append("\n*Add a free Groq or Gemini API key on the Settings page for a personalised AI report.*")
        return "\n".join(lines)
