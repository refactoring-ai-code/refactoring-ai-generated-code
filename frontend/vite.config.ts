import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const securityBackend = {
  target: process.env.GENESIS_API_TARGET ?? "http://127.0.0.1:8000",
  changeOrigin: false,
};

const securityProxy = {
  "^/api/security/session$": securityBackend,
  "^/api/analyses/": securityBackend,
  "^/api/versions/[^/]+/security-scan$": securityBackend,
};

export default defineConfig({
  server: { proxy: securityProxy },
  preview: { proxy: securityProxy },
  plugins: [react()],
  test: {
    environment: "node",
  },
});
