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
      // The demo server's routes. The OACS backend (/api/v1) is called directly; see
      // VITE_OACS_API_URL in src/api.ts.
      "/api": {
        target: "http://localhost:8787",
        changeOrigin: true,
      },
    },
  },
});
