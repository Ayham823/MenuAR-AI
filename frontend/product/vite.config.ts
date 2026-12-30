import basicSsl from "@vitejs/plugin-basic-ssl";
import react from "@vitejs/plugin-react";
import { defineConfig, type Connect, type Plugin, type ProxyOptions } from "vite";

// 8767 (start.ps1) and 8765 (container and browser tests) belong to the existing platform.
export const PORT = 5180;

/** AR Quick Look expects this type. Any other server must send it too. */
const usdzType: Connect.NextHandleFunction = (request, response, next) => {
  if (request.url?.split("?")[0]!.endsWith(".usdz")) response.setHeader("Content-Type", "model/vnd.usdz+zip");
  next();
};
const usdz: Plugin = { name: "usdz-content-type", configureServer: (server) => { server.middlewares.use(usdzType); }, configurePreviewServer: (server) => { server.middlewares.use(usdzType); } };

/**
 * With VITE_SERVICES=http the development server forwards /product to Codex's product server.
 * That server refuses other origins, so only this page's own origin is translated. Any other site stays refused.
 * Never in phone mode: the product server is meant for this computer only.
 */
const API = process.env.PRODUCT_API_ORIGIN ?? "http://127.0.0.1:5182", OWN = [`http://127.0.0.1:${PORT}`, `http://localhost:${PORT}`];
const translate = (request: { getHeader(name: string): unknown; setHeader(name: string, value: string): void }) => { if (OWN.includes(String(request.getHeader("origin")))) request.setHeader("origin", API); };
const proxy: Record<string, ProxyOptions> = { "/product/v1": { target: API, changeOrigin: true, ws: true, configure: (server) => { server.on("proxyReq", translate); server.on("proxyReqWs", translate); } } };

export default defineConfig(({ mode }) => ({
  // `npm run phone` serves a self-signed https page, which phone cameras need.
  plugins: [react(), usdz, ...(mode === "phone" ? [basicSsl()] : [])],
  server: { host: "127.0.0.1", port: PORT, strictPort: true, fs: { allow: [".", "../../configs/engines"] }, ...(process.env.VITE_SERVICES === "http" && mode !== "phone" ? { proxy } : {}) },
  preview: { host: "127.0.0.1", port: PORT, strictPort: true },
  // Fonts stay files: the product server's policy blocks fonts written into the style sheet.
  build: { chunkSizeWarningLimit: 1200, assetsInlineLimit: (file: string) => (file.endsWith(".woff2") ? false : undefined) },
}));
