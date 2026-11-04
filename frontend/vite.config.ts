import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// В dev проксируем /api на Caddy (один origin, без CORS)
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": "/src" } },
  server: { port: 5173, proxy: { "/api": "http://localhost:8080" } },
});
