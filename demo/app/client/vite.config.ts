import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    // The host caps inotify instances (fs.inotify.max_user_instances=128) and
    // they are already saturated, so fall back to polling to avoid EMFILE.
    watch: {
      usePolling: true,
      interval: 400,
      ignored: ["**/node_modules/**", "**/.git/**", "**/data/**"],
    },
    proxy: {
      // Sign-in and the other backend routes go to the OACS FastAPI backend. Listed first:
      // the more specific prefix must win over "/api".
      "/api/v1": {
        target: process.env.OACS_BACKEND_URL ?? "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      "/api": {
        target: "http://localhost:8787",
        changeOrigin: true,
      },
    },
  },
});
