/// <reference types="vite/client" />
interface ImportMetaEnv {
  readonly VITE_SERVICES?: "mock" | "http";
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_DIRECT_CAPTURE?: "1";
  readonly VITE_PUBLIC_MENU_ORIGIN?: string;
}
