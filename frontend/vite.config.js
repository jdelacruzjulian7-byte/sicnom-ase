import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, host: true },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.js"], testTimeout: 30000, hookTimeout: 60000 },
});
