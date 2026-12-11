// Thin client for the Flask API.

async function request(url, options) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({ error: `Server error (${res.status})` }));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

function form(fields) {
  const body = new FormData();
  for (const [k, v] of Object.entries(fields)) {
    if (v === undefined || v === null) continue;
    if (Array.isArray(v)) body.append(k, ...v);
    else body.append(k, v);
  }
  return body;
}

export const api = {
  health: () => request("/api/health"),
  models: () => request("/api/models"),
  history: () => request("/api/history"),
  clearHistory: () => request("/api/history", { method: "DELETE" }),

  analyzeImage: (file, { model, weight }) =>
    request("/api/image", { method: "POST", body: form({ image: file, model, weight }) }),

  // Uses XHR so the upload progress can be shown.
  analyzeVideo(file, { model, weight }, onUploadProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/analyze");
      xhr.upload.onprogress = (e) => e.lengthComputable && onUploadProgress?.(e.loaded / e.total);
      xhr.onload = () => {
        let data;
        try { data = JSON.parse(xhr.responseText); } catch { data = { error: `Server error (${xhr.status})` }; }
        xhr.status < 300 ? resolve(data) : reject(new Error(data.error || `Request failed (${xhr.status})`));
      };
      xhr.onerror = () => reject(new Error("Network error — is the server running?"));
      xhr.send(form({ video: file, model, weight }));
    });
  },

  aiStatus: () => request("/api/settings/ai"),
  aiSaveKey: (provider, apiKey) => request("/api/settings/ai", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider, api_key: apiKey }) }),
  aiTest: (provider) => request("/api/settings/ai/test", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider }) }),
  aiRemoveKey: (provider) => request("/api/settings/ai", {
    method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider }) }),

  liveStart: ({ model, weight }) => request("/api/live/start", { method: "POST", body: form({ model, weight }) }),
  liveFrame: (sessionId, blob) =>
    request("/api/live/frame", { method: "POST", body: form({ session_id: sessionId, frame: [blob, "frame.jpg"] }) }),
  liveStop: (sessionId) => request("/api/live/stop", { method: "POST", body: form({ session_id: sessionId }) }),
};
