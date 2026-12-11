import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// During development (`npm run dev`) API calls are proxied to the Flask server on :8000.
// `npm run build` writes to dist/, which Flask serves directly.
const backend = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: { "/api": backend, "/outputs": backend, "/reports": backend },
  },
});
