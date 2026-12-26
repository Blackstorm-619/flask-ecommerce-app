import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// The SPA talks to Flask same-origin: in dev, Vite proxies /api to the Flask
// server so the session cookie and CSRF token work without CORS.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const apiTarget = env.API_TARGET ?? "http://127.0.0.1:5000";
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: { "/api": { target: apiTarget, changeOrigin: false } },
    },
    preview: {
      proxy: { "/api": { target: apiTarget, changeOrigin: false } },
    },
  };
});
