// Brain Explorer API access.
//
// Default ("static") mode: everything is answered in the browser from the data in
// public/data/ (see src/lib/localApi.js). No server needed.
//
// Backend mode: set VITE_API_BASE to the URL of the Flask API in ./backend and every
// request goes over the network instead (see README, "Optional: Flask backend").
const REMOTE = (import.meta.env.VITE_API_BASE || '').trim().replace(/\/+$/, '')

export const USE_BACKEND = REMOTE !== ''
export const API_BASE = USE_BACKEND ? REMOTE : 'https://brain-explorer.local'

export const apiFetch = USE_BACKEND
  ? (url, opts) => fetch(url, opts)
  : (url, opts) => import('./lib/localApi.js').then((m) => m.localFetch(url, opts))
