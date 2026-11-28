// App-level settings. Only VITE_* env vars reach the browser: never put secrets here.

const env = import.meta.env

export const APP_NAME: string = env.VITE_APP_NAME?.trim() || 'Assistente'

// Empty = same origin (dev proxy or the backend serving dist/).
export const API_URL: string = (env.VITE_API_URL?.trim() || '').replace(/\/+$/, '')

export const MAPTILER_API_KEY: string = env.VITE_MAPTILER_API_KEY?.trim() || ''

// Same caps as the backend (router.MAX_SUGGESTIONS / MAX_OPTIONS) and the channels.
export const MAX_SUGGESTIONS = 3
export const MAX_QUESTION_OPTIONS = 4

// Shown on the empty screen. Edit for the product.
export const EXAMPLE_PROMPTS: string[] = [
  'O que você consegue fazer por mim?',
  'Quais documentos você usa para responder?',
  'Mostre no mapa os pontos mais relevantes',
]

export const WELCOME_TEXT =
  'Pergunte em linguagem natural. Eu mostro os passos, cito as fontes e peço confirmação antes de qualquer ação.'
