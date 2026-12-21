/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** The OACS backend's origin, e.g. http://localhost:8000 (the default). */
  readonly VITE_OACS_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
