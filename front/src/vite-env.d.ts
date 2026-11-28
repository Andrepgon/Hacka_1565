/// <reference types="vite/client" />

// Tipos das variáveis VITE_* lidas em src/config.ts.
interface ImportMetaEnv {
  readonly VITE_APP_NAME?: string
  readonly VITE_API_URL?: string
  readonly VITE_MAPTILER_API_KEY?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
