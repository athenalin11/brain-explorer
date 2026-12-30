// Client-side replacement for the Flask backend: answers the same routes from data
// bundled in public/data/, so the site needs no server.
import pako from 'pako'
import { Store, QueryError, makeNifti } from './store.js'

const BASE = (import.meta.env?.BASE_URL ?? '/')

let loader = async (name) => {
  const res = await fetch(`${BASE}data/${name}`)
  if (!res.ok) throw new Error(`Failed to load data/${name} (HTTP ${res.status})`)
  return new Uint8Array(await res.arrayBuffer())
}
/** Override how data files are read (used by the Node verification script). */
export function setLoader(fn) { loader = fn }

const isGzip = (b) => b[0] === 0x1f && b[1] === 0x8b
const gunzip = (b) => (isGzip(b) ? pako.ungzip(b) : b)
const toBuffer = (u8) => u8.buffer.slice(u8.byteOffset, u8.byteOffset + u8.byteLength)
const parseJson = (u8) => JSON.parse(new TextDecoder('utf-8').decode(u8))

let storePromise = null
let studiesPromise = null

export function getStore() {
  if (!storePromise) {
    storePromise = (async () => {
      const [idsRaw, termsRaw, matRaw, coordRaw] = await Promise.all([
        loader('study_ids.json'), loader('terms.json'),
        loader('term_matrix.bin.gz'), loader('coords.bin.gz'),
      ])
      const ids = parseJson(gunzip(idsRaw))
      const terms = parseJson(gunzip(termsRaw))

      const mat = toBuffer(gunzip(matRaw))
      const [nterms, nnz] = new Int32Array(mat, 0, 2)
      const termIndptr = new Int32Array(mat, 8, nterms + 1)
      const termIndices = new Int32Array(mat, 8 + 4 * (nterms + 1), nnz)

      const co = toBuffer(gunzip(coordRaw))
      const n = new Int32Array(co, 0, 1)[0]
      const coordStudy = new Int32Array(co, 4, n)
      const xyz = new Float32Array(co, 4 + 4 * n, 3 * n)
      return new Store({ ids, terms, termIndptr, termIndices, coordStudy, xyz })
    })().catch((e) => { storePromise = null; throw e })
  }
  return storePromise
}

async function getStoreWithStudies() {
  const store = await getStore()
  if (!store.studyRows) {
    if (!studiesPromise) {
      studiesPromise = loader('studies.json.gz')
        .then((raw) => store.setStudyRows(parseJson(gunzip(raw))))
        .catch((e) => { studiesPromise = null; throw e })
    }
    await studiesPromise
  }
  return store
}

// ---------- helpers ----------
const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json' } })

const num = (params, name, dflt) => {
  const raw = params.get(name)
  if (raw === null || raw === '') return dflt
  const v = Number(raw)
  if (!Number.isFinite(v)) throw new QueryError(`Bad number for '${name}'`)
  return v
}

const parseCoords = (s) => {
  const p = s.split('_').map(Number)
  if (p.length !== 3 || p.some((v) => !Number.isFinite(v))) {
    throw new QueryError('Invalid coordinate format. Use x_y_z (e.g. 0_-52_26)')
  }
  return p
}

const niiCache = new Map() // tiny LRU
const yieldToUi = () => new Promise((r) => setTimeout(r, 0))

async function route(url) {
  const u = new URL(url, 'https://brain-explorer.local')
  const params = u.searchParams
  const path = u.pathname.replace(/\/+$/, '') || '/'
  const seg = path.split('/').slice(1).map(decodeURIComponent)

  if (path === '/health') {
    const s = await getStore()
    return json({ ok: true, studies: s.n, terms: s.terms.length, coordinates: s.nCoords })
  }

  if (path === '/terms') {
    const s = await getStore()
    return json({ terms: s.searchTerms(params.get('search'), num(params, 'limit', 0) || null) })
  }

  if (seg[0] === 'terms' && seg[2] === 'studies' && seg.length === 3) {
    const s = await getStore()
    const mask = s.termMask(seg[1])
    return json({ term: seg[1], count: s.count(mask), studies: s.studyIdsFor(mask) })
  }

  if (path === '/locations/decode') {
    const s = await getStore()
    const x = num(params, 'x', 0), y = num(params, 'y', 0), z = num(params, 'z', 0)
    await yieldToUi()
    const { n, results } = s.decodeLocation(x, y, z, num(params, 'r', 10), num(params, 'limit', 20))
    return json({ coordinates: [x, y, z], n_studies: n, results })
  }

  if (seg[0] === 'locations' && seg[2] === 'studies' && seg.length === 3) {
    const s = await getStore()
    const [x, y, z] = parseCoords(seg[1])
    const r = num(params, 'r', 6)
    const mask = s.coordMask(x, y, z, r)
    return json({ coordinates: [x, y, z], r, count: s.count(mask), studies: s.studyIdsFor(mask) })
  }

  if (seg[0] === 'query' && seg.length >= 3) {
    // the query itself may not contain "/" (it is percent-encoded), but be tolerant
    const kind = seg[seg.length - 1]
    const q = seg.slice(1, -1).join('/')
    const r = num(params, 'r', 6)

    if (kind === 'studies') {
      const s = await getStoreWithStudies()
      const mask = s.evaluate(q, r)
      return json({ query: q, count: s.count(mask), results: s.studiesFor(mask) })
    }
    if (kind === 'locations') {
      const s = await getStore()
      const mask = s.evaluate(q, r)
      const { total, rows } = s.locationsFor(mask, num(params, 'limit', 200), num(params, 'offset', 0))
      return json({ query: q, studies: s.count(mask), total, results: rows })
    }
    if (kind === 'nii') {
      const kernel = params.get('kernel') || 'gauss'
      if (kernel !== 'gauss' && kernel !== 'sphere') throw new QueryError("kernel must be 'gauss' or 'sphere'")
      const fwhm = num(params, 'fwhm', 10), stat = params.get('stat') || 'association'
      const key = JSON.stringify([q, kernel, fwhm, r, stat])
      if (!niiCache.has(key)) {
        const s = await getStore()
        await yieldToUi()
        const dens = s.densityMap(s.evaluate(q, r), kernel, fwhm, r, stat)
        niiCache.set(key, pako.gzip(makeNifti(dens)))
        while (niiCache.size > 16) niiCache.delete(niiCache.keys().next().value)
      }
      return new Response(niiCache.get(key), {
        status: 200, headers: { 'Content-Type': 'application/octet-stream' },
      })
    }
  }

  if (seg[0] === 'dissociate' && seg.length === 4) {
    const s = await getStore()
    const [, kind, a, b] = seg
    if (kind === 'terms') {
      const ma = s.termMask(a), mb = s.termMask(b)
      const diff = (p, q) => p.map((v, i) => (v && !q[i] ? 1 : 0))
      const ab = diff(ma, mb), ba = diff(mb, ma)
      return json({
        query: { term_a: a.replace(/_/g, ' '), term_b: b.replace(/_/g, ' ') },
        results: {
          [`${a}_not_${b}`]: { count: s.count(ab), studies: s.studyIdsFor(ab) },
          [`${b}_not_${a}`]: { count: s.count(ba), studies: s.studyIdsFor(ba) },
        },
      })
    }
    if (kind === 'locations') {
      const pa = parseCoords(a), pb = parseCoords(b), tol = num(params, 'r', 8)
      const ma = s.coordMask(...pa, tol), mb = s.coordMask(...pb, tol)
      const diff = (p, q) => p.map((v, i) => (v && !q[i] ? 1 : 0))
      const ab = diff(ma, mb), ba = diff(mb, ma)
      return json({
        query: { coords_a: pa, coords_b: pb, tolerance_mm: tol },
        results: {
          coords_a_not_b: { coordinates: pa, count: s.count(ab), studies: s.studyIdsFor(ab) },
          coords_b_not_a: { coordinates: pb, count: s.count(ba), studies: s.studyIdsFor(ba) },
        },
      })
    }
  }

  return json({ error: `Not found: ${path}` }, 404)
}

/** Drop-in for fetch() against the Brain Explorer API. */
export async function localFetch(url, opts = {}) {
  const aborted = () => new DOMException('Aborted', 'AbortError')
  if (opts.signal?.aborted) throw aborted()
  let res
  try {
    res = await route(String(url))
  } catch (e) {
    if (e instanceof QueryError) res = json({ error: e.message }, 400)
    else throw e
  }
  if (opts.signal?.aborted) throw aborted()
  return res
}
