import basicSsl from "@vitejs/plugin-basic-ssl";
import react from "@vitejs/plugin-react";
import { defineConfig, type Connect, type Plugin } from "vite";

// 8767 (start.ps1) and 8765 (container and browser tests) belong to the existing platform.
export const PORT = 5180;

/** AR Quick Look expects this type. Any other server must send it too. */
const usdzType: Connect.NextHandleFunction = (request, response, next) => {
  if (request.url?.split("?")[0]!.endsWith(".usdz")) response.setHeader("Content-Type", "model/vnd.usdz+zip");
  next();
};
const usdz: Plugin = { name: "usdz-content-type", configureServer: (server) => { server.middlewares.use(usdzType); }, configurePreviewServer: (server) => { server.middlewares.use(usdzType); } };

export default defineConfig(({ mode }) => ({
  // `npm run phone` serves a self-signed https page, which phone cameras need.
  plugins: [react(), usdz, ...(mode === "phone" ? [basicSsl()] : [])],
  server: { host: "127.0.0.1", port: PORT, strictPort: true },
  preview: { host: "127.0.0.1", port: PORT, strictPort: true },
  build: { chunkSizeWarningLimit: 1200 },
}));
