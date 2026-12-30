// Compare the in-browser API (src/lib/localApi.js) with the Flask backend.
//   1. start the backend:   (cd backend && python app.py)        -> http://localhost:8000
//   2. run:                 node scripts/verify_local_api.mjs [http://localhost:8000]
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import pako from 'pako'
import { localFetch, setLoader } from '../src/lib/localApi.js'

const here = path.dirname(fileURLToPath(import.meta.url))
const REMOTE = process.argv[2] || 'http://localhost:8000'
setLoader(async (name) => new Uint8Array(fs.readFileSync(path.join(here, '..', 'public', 'data', name))))

let failed = 0
const ok = (name, cond, extra = '') => {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${extra ? '  ' + extra : ''}`)
  if (!cond) failed++
}
const canon = (v) => (Array.isArray(v) ? v.map(canon)
  : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])])) : v)
const same = (a, b) => JSON.stringify(canon(a)) === JSON.stringify(canon(b))
const enc = encodeURIComponent

async function both(p) {
  const [l, r] = await Promise.all([localFetch(`https://x.local${p}`), fetch(`${REMOTE}${p}`)])
  return [l, r]
}

async function compareJson(name, p, pick = (x) => x) {
  const [l, r] = await both(p)
  const [lj, rj] = [await l.json(), await r.json()]
  ok(name, l.status === r.status && same(pick(lj), pick(rj)), `(HTTP ${l.status}/${r.status})`)
}

const queries = ['memory', 'memory AND hippocampus', 'pain NOT emotion', '[0,-52,26]',
                 '(memory OR attention) NOT visual', 'working memory', 'notarealterm12345', 'memory AND']

await compareJson('terms (all)', '/terms')
await compareJson('terms search', '/terms?search=mem&limit=10')
await compareJson('term studies', '/terms/memory/studies')
await compareJson('location studies', '/locations/0_-52_26/studies?r=6')
await compareJson('decode', '/locations/decode?x=0&y=-52&z=26&r=10&limit=20',
  (x) => ({ n: x.n_studies, t: (x.results || []).map((e) => [e.term, e.studies]) }))
for (const q of queries) {
  await compareJson(`studies  ${q}`, `/query/${enc(q)}/studies`)
  await compareJson(`locs     ${q}`, `/query/${enc(q)}/locations?limit=50&offset=10`)
}
await compareJson('dissociate terms', '/dissociate/terms/posterior_cingulate/ventromedial_prefrontal')
await compareJson('dissociate locs', '/dissociate/locations/0_-52_26/-2_50_-6')

// NIfTI maps: parse both and compare voxel values
function parseNii(buf) {
  const raw = pako.ungzip(buf)
  const dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength)
  const off = dv.getFloat32(108, true)
  const dim = [1, 2, 3].map((i) => dv.getInt16(40 + 2 * i, true))
  const n = dim[0] * dim[1] * dim[2]
  const data = new Float32Array(raw.buffer.slice(raw.byteOffset + off, raw.byteOffset + off + 4 * n))
  return { dim, data }
}
for (const qs of [`memory&fwhm=10`, `memory&kernel=sphere&r=6`, `pain NOT emotion&fwhm=8`, `[0,-52,26]&fwhm=12`]) {
  const [qq, rest] = [qs.split('&')[0], qs.split('&').slice(1).join('&')]
  const p = `/query/${enc(qq)}/nii?${rest}`
  const [l, r] = await both(p)
  const [a, b] = [parseNii(new Uint8Array(await l.arrayBuffer())), parseNii(new Uint8Array(await r.arrayBuffer()))]
  let maxDiff = 0, maxAbs = 0
  for (let i = 0; i < a.data.length; i++) {
    maxDiff = Math.max(maxDiff, Math.abs(a.data[i] - b.data[i]))
    maxAbs = Math.max(maxAbs, Math.abs(b.data[i]))
  }
  ok(`nii  ${qs}`, same(a.dim, b.dim) && maxDiff <= 1e-5 * Math.max(1, maxAbs) + 1e-7,
    `dims ${a.dim} maxDiff=${maxDiff.toExponential(2)} (max |v|=${maxAbs.toExponential(2)})`)
}

console.log(failed ? `\n${failed} check(s) FAILED` : '\nAll checks passed')
process.exit(failed ? 1 : 0)
