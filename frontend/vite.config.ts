import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies the API so the browser talks to one origin (same as production, where FastAPI serves dist/).
const api = process.env.AUTORAX_API ?? "http://localhost:8000";
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/v1": api, "/health": api, "/ready": api } },
});
