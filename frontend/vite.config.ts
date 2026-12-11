import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The Playwright suite points Vite at its disposable API so a developer's
// normal 8002 server is never touched.
const apiTarget = process.env.CHATTER_API_PROXY ?? "http://127.0.0.1:8002";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/v1": {
        target: apiTarget,
        changeOrigin: false,
      },
      "/health": {
        target: apiTarget,
        changeOrigin: false,
      },
      "/ws": {
        target: apiTarget.replace(/^http/, "ws"),
        ws: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
