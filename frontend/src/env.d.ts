/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URLS?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

interface TripMakerAndroidBridge {
  speak?: (text: string, lang?: string) => boolean
  stopSpeaking?: () => void
  isTtsReady?: () => boolean
  setKeepScreenOn?: (keepOn: boolean) => void
  setSystemBarsDark?: (dark: boolean) => void
  isPowerSaveMode?: () => boolean
  openUri?: (uri: string) => boolean
  shareFile?: (filename: string, contentBase64: string, mimeType: string) => boolean
  saveToDownloads?: (filename: string, contentBase64: string, mimeType: string) => boolean
}

declare global {
  interface Window {
    TripMakerAndroid?: TripMakerAndroidBridge
    __TAURI_INTERNALS__?: unknown
  }
}

export {}
