import basicSsl from "@vitejs/plugin-basic-ssl";
import react from "@vitejs/plugin-react";
import { readdir, readFile, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { promisify } from "node:util";
import { brotliCompress, constants } from "node:zlib";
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
 * Writes a Brotli copy beside each built file and each sample model that gets clearly smaller. The product server sends the
 * copy to browsers that accept it. index.html has none: its name never changes, so an old copy could outlive it.
 */
const squeeze = promisify(brotliCompress), PACKED = /^assets[\\/].*\.(js|css)$|^demo[\\/]models[\\/].*\.glb$/;
function packed(): Plugin {
  let out = "";
  return {
    name: "packed-copies", apply: "build", configResolved: (config) => { out = resolve(config.root, config.build.outDir); },
    closeBundle: async () => {
      const names = (await readdir(out, { recursive: true })).filter((name) => PACKED.test(name));
      await Promise.all(names.map(async (name) => {
        const file = resolve(out, name), whole = await readFile(file), small = await squeeze(whole, { params: { [constants.BROTLI_PARAM_QUALITY]: name.endsWith(".glb") ? 5 : 11, [constants.BROTLI_PARAM_SIZE_HINT]: whole.length } });
        if (small.length < whole.length * 0.9) await writeFile(`${file}.br`, small); else await rm(`${file}.br`, { force: true });
      }));
    },
  };
}
/** Guests are most of the visitors, so the page asks for the parts of the menu at once and not after the main script has run. */
const guestFirst: Plugin = {
  name: "guest-first", apply: "build",
  transformIndexHtml: { order: "post", handler: (_, { bundle = {} }) => {
    const chunks = Object.values(bundle).filter((item) => item.type === "chunk"), entry = chunks.find((item) => item.isEntry), menu = chunks.find((item) => item.facadeModuleId?.endsWith("features/customer/index.tsx"));
    if (!entry || !menu) throw new Error("The guest menu has no chunk of its own");
    const known = new Set([entry.fileName, ...entry.imports]), wanted = [menu.fileName, ...menu.imports].filter((name) => !known.has(name));
    return wanted.map((name) => ({ tag: "link", attrs: { rel: "modulepreload", crossorigin: true, href: `/${name}` }, injectTo: "head" as const }));
  } },
};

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
  plugins: [react(), usdz, guestFirst, packed(), ...(mode === "phone" ? [basicSsl()] : [])],
  server: { host: "127.0.0.1", port: PORT, strictPort: true, fs: { allow: [".", "../../configs/engines"] }, ...(process.env.VITE_SERVICES === "http" && mode !== "phone" ? { proxy } : {}) },
  preview: { host: "127.0.0.1", port: PORT, strictPort: true },
  // Fonts stay files: the product server's policy blocks fonts written into the style sheet.
  // Written out, so that a build without the switch leaves the whole page away. See src/lib/direct.ts.
  define: { "import.meta.env.VITE_DIRECT_CAPTURE": JSON.stringify(process.env.VITE_DIRECT_CAPTURE ?? "") },
  build: { chunkSizeWarningLimit: 1200, assetsInlineLimit: (file: string) => (file.endsWith(".woff2") ? false : undefined) },
}));
