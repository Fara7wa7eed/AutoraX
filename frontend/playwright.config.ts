import { defineConfig } from "@playwright/test";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

// End-to-end against the real stack: FastAPI (fresh SQLite, real DataCo replay + data pack) serving the built
// dashboard on one port. Uses the installed Microsoft Edge, so no browser download is needed. Run `npm run build` first.
const demoURL = process.env.AUTORAX_DEMO_URL;
const port = process.env.AUTORAX_TEST_PORT ?? "8010";
const db = join(tmpdir(), `autorax_e2e_${Date.now()}.db`).split("\\").join("/");
const python = process.env.AUTORAX_TEST_PYTHON
  ?? resolve(process.cwd(), "..", ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  workers: 1,
  use: { baseURL: demoURL ?? `http://localhost:${port}`, channel: process.env.AUTORAX_TEST_BROWSER ?? "msedge", headless: true },
  webServer: demoURL ? undefined : {
    command: `"${python}" -m uvicorn app.main:app --port ${port}`,
    cwd: "../backend",
    url: `http://localhost:${port}/ready`,
    timeout: 300_000,
    reuseExistingServer: false,
    env: {
      ADMIN_TOKEN: "browser-test-only",
      DATABASE_URL: `sqlite:///${db}`,
      STATIC_DIR: "../frontend/dist",
      LLM_PROVIDER: "none",
      RETRIEVAL_BACKEND: "bm25",
      N8N_REVIEW_SYNC_WEBHOOK_URL: "",
      N8N_OPERATIONAL_CHAT_WEBHOOK_URL: "",
      N8N_KNOWLEDGE_WEBHOOK_URL: "",
      MANAGED_KNOWLEDGE_DIR: db + "-knowledge",
      OPENAI_API_KEY: "",
      N8N_APPROVAL_FOLLOWUP_WEBHOOK_URL: "",
      N8N_OPERATIONAL_SUBMISSION_WEBHOOK_URL: "",
      N8N_ORDER_PROCESSING_WEBHOOK_URL: "",
    },
  },
});
