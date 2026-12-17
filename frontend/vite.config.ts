import { defineConfig } from "vite";
export default defineConfig({
  server: {
    host: "127.0.0.1",
    proxy: Object.fromEntries(
      ["/cases", "/auth", "/audit", "/me"].map((k) => [
        k,
        "http://127.0.0.1:8000",
      ]),
    ),
  },
});
