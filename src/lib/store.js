// In-memory Neurosynth store: a JavaScript port of backend/neurosynth_store.py.
// Pure logic (no DOM / fetch) so it can run in the browser and in Node tests.

export const SHAPE = [91, 109, 91]            // MNI152 2 mm grid
export const NVOX = SHAPE[0] * SHAPE[1] * SHAPE[2]
const X0 = 90, Y0 = -126, Z0 = -72            // x = -2i + 90, y = 2j - 126, z = 2k - 72
const BASE_VOXEL = 2.0

export class QueryError extends Error {}

// numpy.rint: round half to even
function rint(v) {
  const f = Math.floor(v)
  const d = v - f
  if (d < 0.5) return f
  if (d > 0.5) return f + 1
  return f % 2 === 0 ? f : f + 1
}

export class Store {
  /**
   * @param {{ids:string[], terms:string[], termIndptr:Int32Array, termIndices:Int32Array,
   *          coordStudy:Int32Array, xyz:Float32Array}} d
   */
  constructor(d) {
    this.studyIds = d.ids
    this.n = d.ids.length
    this.terms = d.terms
    this.termIndex = new Map(d.terms.map((t, i) => [t, i]))
    this.indptr = d.termIndptr
    this.indices = d.termIndices
    this.termDf = new Int32Array(d.terms.length)
    for (let i = 0; i < d.terms.length; i++) this.termDf[i] = this.indptr[i + 1] - this.indptr[i]
    this.coordStudy = d.coordStudy
    this.xyz = d.xyz
    this.nCoords = d.coordStudy.length
    this.studyRows = null       // lazily attached: [[year, journal, title, authors], ...]
    this._allMap = new Map()
  }

  setStudyRows(rows) { this.studyRows = rows }

  // ---------- basic lookups ----------
  searchTerms(q, limit) {
    let out = this.terms
    if (q) {
      const s = q.trim().toLowerCase()
      out = out.filter(t => t.includes(s))
      out.sort((a, b) => {
        const pa = a.startsWith(s) ? 0 : 1, pb = b.startsWith(s) ? 0 : 1
        if (pa !== pb) return pa - pb
        return a < b ? -1 : a > b ? 1 : 0
      })
    }
    return limit ? out.slice(0, limit) : out
  }

  termMask(term) {
    const t = term.trim().toLowerCase().replace(/_/g, ' ')
    const i = this.termIndex.get(t)
    if (i === undefined) throw new QueryError(`Unknown term: ${term}`)
    const mask = new Uint8Array(this.n)
    for (let j = this.indptr[i]; j < this.indptr[i + 1]; j++) mask[this.indices[j]] = 1
    return mask
  }

  coordMask(x, y, z, r = 6.0) {
    const mask = new Uint8Array(this.n)
    const r2 = r * r
    const xyz = this.xyz
    for (let i = 0, p = 0; i < this.nCoords; i++, p += 3) {
      const dx = xyz[p] - x, dy = xyz[p + 1] - y, dz = xyz[p + 2] - z
      if (dx * dx + dy * dy + dz * dz <= r2) mask[this.coordStudy[i]] = 1
    }
    return mask
  }

  // ---------- query language ----------
  // term | [x,y,z] | ( expr ) | expr AND expr | expr OR expr | expr NOT expr | NOT expr
  evaluate(query, r = 6.0) {
    const toks = Store.tokenize(query)
    if (!toks.length) throw new QueryError('Empty query')
    let pos = 0
    const peek = () => (pos < toks.length ? toks[pos] : null)
    const take = () => toks[pos++]
    const inv = m => { const o = new Uint8Array(m.length); for (let i = 0; i < m.length; i++) o[i] = m[i] ? 0 : 1; return o }
    const and = (a, b) => { const o = new Uint8Array(a.length); for (let i = 0; i < a.length; i++) o[i] = a[i] & b[i]; return o }
    const andNot = (a, b) => { const o = new Uint8Array(a.length); for (let i = 0; i < a.length; i++) o[i] = a[i] & (b[i] ? 0 : 1); return o }
    const or = (a, b) => { const o = new Uint8Array(a.length); for (let i = 0; i < a.length; i++) o[i] = a[i] | b[i]; return o }

    const primary = () => {
      const t = peek()
      if (t === null) throw new QueryError('Unexpected end of query')
      if (t === 'NOT') { take(); return inv(primary()) }
      if (t === '(') {
        take()
        const v = exprOr()
        if (peek() !== ')') throw new QueryError('Missing )')
        take()
        return v
      }
      if (t === 'AND' || t === 'OR' || t === ')') throw new QueryError(`Unexpected '${t}'`)
      take()
      if (t.startsWith('[')) {
        const parts = t.slice(1, -1).split(',').map(s => Number(s))
        if (parts.length !== 3 || parts.some(v => !Number.isFinite(v))) throw new QueryError(`Bad coordinate: ${t}`)
        return this.coordMask(parts[0], parts[1], parts[2], r)
      }
      return this.termMask(t)
    }
    const exprAnd = () => {
      let v = primary()
      while (peek() === 'AND' || peek() === 'NOT') {
        const op = take()
        const rhs = primary()
        v = op === 'AND' ? and(v, rhs) : andNot(v, rhs)
      }
      return v
    }
    const exprOr = () => {
      let v = exprAnd()
      while (peek() === 'OR') { take(); v = or(v, exprAnd()) }
      return v
    }
    const out = exprOr()
    if (pos !== toks.length) throw new QueryError(`Unexpected '${toks[pos]}'`)
    return out
  }

  static tokenize(q) {
    const raw = (q || '').match(/\[[^\]]*\]|\(|\)|[^\s()[\]]+/g) || []
    const toks = []
    let words = []
    for (const t of raw) {
      if (t === 'AND' || t === 'OR' || t === 'NOT' || t === '(' || t === ')' || t.startsWith('[')) {
        if (words.length) { toks.push(words.join(' ')); words = [] }
        toks.push(t)
      } else words.push(t)
    }
    if (words.length) toks.push(words.join(' '))
    return toks
  }

  // ---------- results ----------
  count(mask) { let c = 0; for (let i = 0; i < mask.length; i++) c += mask[i]; return c }

  studyIdsFor(mask) {
    const out = []
    for (let i = 0; i < this.n; i++) if (mask[i]) out.push(this.studyIds[i])
    return out
  }

  studiesFor(mask) {
    if (!this.studyRows) throw new Error('study details not loaded')
    const out = []
    for (let i = 0; i < this.n; i++) {
      if (!mask[i]) continue
      const [year, journal, title, authors] = this.studyRows[i]
      out.push({ study_id: this.studyIds[i], year, journal, title, authors })
    }
    return out
  }

  locationsFor(mask, limit = 200, offset = 0) {
    let total = 0
    const rows = []
    const end = limit && limit > 0 ? offset + limit : Infinity
    for (let i = 0; i < this.nCoords; i++) {
      if (!mask[this.coordStudy[i]]) continue
      if (total >= offset && total < end) {
        rows.push({ study_id: this.studyIds[this.coordStudy[i]],
                    x: this.xyz[3 * i], y: this.xyz[3 * i + 1], z: this.xyz[3 * i + 2] })
      }
      total++
    }
    return { total, rows }
  }

  /** Terms over-represented among studies reporting activation near (x,y,z). */
  decodeLocation(x, y, z, r = 10.0, limit = 20, minStudies = 5) {
    const mask = this.coordMask(x, y, z, r)
    const n = this.count(mask)
    if (n === 0) return { n, results: [] }
    const nt = this.terms.length
    const k = new Int32Array(nt)
    for (let c = 0; c < nt; c++) {
      let s = 0
      for (let j = this.indptr[c]; j < this.indptr[c + 1]; j++) s += mask[this.indices[j]]
      k[c] = s
    }
    const zs = new Float64Array(nt), exp = new Float64Array(nt)
    for (let c = 0; c < nt; c++) {
      const p = this.termDf[c] / this.n
      exp[c] = n * p
      const sd = Math.sqrt(Math.max(n * p * (1 - p), 1e-9))
      zs[c] = (k[c] - exp[c]) / sd
    }
    const order = Array.from({ length: nt }, (_, i) => i).sort((a, b) => zs[b] - zs[a])
    const results = []
    for (const i of order) {
      if (k[i] >= minStudies && this.termDf[i] >= minStudies) {
        results.push({ term: this.terms[i], studies: k[i], z: zs[i], lift: exp[i] ? k[i] / exp[i] : null })
        if (results.length >= limit) break
      }
    }
    return { n, results }
  }

  // ---------- NIfTI maps (grid layout is x-fastest, like NIfTI) ----------
  gridCounts(mask) {
    const keys = []
    for (let i = 0; i < this.nCoords; i++) {
      const sid = this.coordStudy[i]
      if (!mask[sid]) continue
      const gi = rint((X0 - this.xyz[3 * i]) / 2)
      const gj = rint((this.xyz[3 * i + 1] - Y0) / 2)
      const gk = rint((this.xyz[3 * i + 2] - Z0) / 2)
      if (gi < 0 || gi >= SHAPE[0] || gj < 0 || gj >= SHAPE[1] || gk < 0 || gk >= SHAPE[2]) continue
      keys.push(sid * NVOX + (gi + SHAPE[0] * (gj + SHAPE[1] * gk)))   // each study counts once per voxel
    }
    const arr = Float64Array.from(keys).sort()
    const grid = new Float32Array(NVOX)
    for (let i = 0; i < arr.length; i++) {
      if (i > 0 && arr[i] === arr[i - 1]) continue
      grid[arr[i] % NVOX] += 1
    }
    return grid
  }

  static smooth(grid, kernel, fwhm, r) {
    return kernel === 'sphere' ? sphereSmooth(grid, r) : gaussSmooth(grid, fwhm)
  }

  allSmoothed(kernel, fwhm, r) {
    const key = `${kernel}|${fwhm.toFixed(2)}|${r.toFixed(2)}`
    if (!this._allMap.has(key)) {
      const all = this.gridCounts(new Uint8Array(this.n).fill(1))
      const sm = Store.smooth(all, kernel, fwhm, r)
      for (let i = 0; i < sm.length; i++) sm[i] /= this.n
      this._allMap.set(key, sm)
    }
    return this._allMap.get(key)
  }

  /** Returns Float32Array (x-fastest, shape SHAPE). */
  densityMap(mask, kernel = 'gauss', fwhm = 10.0, r = 6.0, stat = 'association') {
    const nq = this.count(mask)
    if (nq === 0) throw new QueryError('No studies match this query')
    const dens = Store.smooth(this.gridCounts(mask), kernel, fwhm, r)
    for (let i = 0; i < dens.length; i++) dens[i] /= nq
    if (stat === 'association') {
      const bg = this.allSmoothed(kernel, fwhm, r)
      for (let i = 0; i < dens.length; i++) dens[i] -= bg[i]
    }
    return dens
  }
}

// scipy.ndimage.gaussian_filter(mode="constant", truncate=4.0), applied separably
function gaussSmooth(grid, fwhm) {
  const sigma = Math.max(fwhm, 0.1) / 2.3548 / BASE_VOXEL
  const rad = Math.floor(4.0 * sigma + 0.5)
  const w = new Float64Array(2 * rad + 1)
  let sum = 0
  for (let i = -rad; i <= rad; i++) { w[i + rad] = Math.exp(-0.5 * (i * i) / (sigma * sigma)); sum += w[i + rad] }
  for (let i = 0; i < w.length; i++) w[i] /= sum

  const [nx, ny, nz] = SHAPE
  const strides = [1, nx, nx * ny]
  const dims = [nx, ny, nz]
  let src = grid
  for (let axis = 0; axis < 3; axis++) {
    const dst = new Float32Array(NVOX)
    const st = strides[axis], n = dims[axis]
    const other = [0, 1, 2].filter(a => a !== axis)
    for (let b = 0; b < dims[other[1]]; b++) {
      for (let a = 0; a < dims[other[0]]; a++) {
        const base = a * strides[other[0]] + b * strides[other[1]]
        for (let i = 0; i < n; i++) {
          const lo = Math.max(0, i - rad), hi = Math.min(n - 1, i + rad)
          let acc = 0
          for (let j = lo; j <= hi; j++) acc += src[base + j * st] * w[j - i + rad]
          dst[base + i * st] = acc
        }
      }
    }
    src = dst
  }
  return src
}

// scipy.ndimage.convolve with a normalised ball kernel, zero padding
function sphereSmooth(grid, r) {
  const rad = Math.max(r / BASE_VOXEL, 0.5)
  const m = Math.ceil(rad)
  const offs = []
  for (let dx = -m; dx <= m; dx++) for (let dy = -m; dy <= m; dy++) for (let dz = -m; dz <= m; dz++) {
    if (dx * dx + dy * dy + dz * dz <= rad * rad) offs.push([dx, dy, dz])
  }
  const wgt = 1 / offs.length
  const [nx, ny, nz] = SHAPE
  const out = new Float32Array(NVOX)
  for (let k = 0; k < nz; k++) for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const v = grid[i + nx * (j + ny * k)]
    if (v === 0) continue
    const add = v * wgt
    for (const [dx, dy, dz] of offs) {          // the kernel is symmetric, so scatter == gather
      const a = i + dx, b = j + dy, c = k + dz
      if (a < 0 || a >= nx || b < 0 || b >= ny || c < 0 || c >= nz) continue
      out[a + nx * (b + ny * c)] += add
    }
  }
  return out
}

/** Build a NIfTI-1 file (float32, MNI152 2 mm affine) from an x-fastest array. */
export function makeNifti(data) {
  const [nx, ny, nz] = SHAPE
  const buf = new ArrayBuffer(352 + data.length * 4)
  const dv = new DataView(buf)
  dv.setInt32(0, 348, true)                                   // sizeof_hdr
  ;[3, nx, ny, nz, 1, 1, 1, 1].forEach((v, i) => dv.setInt16(40 + 2 * i, v, true))
  dv.setInt16(70, 16, true)                                   // datatype float32
  dv.setInt16(72, 32, true)                                   // bitpix
  ;[1, 2, 2, 2, 0, 0, 0, 0].forEach((v, i) => dv.setFloat32(76 + 4 * i, v, true))
  dv.setFloat32(108, 352, true)                               // vox_offset
  dv.setFloat32(112, 1, true)                                 // scl_slope
  dv.setUint8(123, 2)                                         // xyzt_units: mm
  dv.setInt16(254, 2, true)                                   // sform_code
  ;[-2, 0, 0, X0].forEach((v, i) => dv.setFloat32(280 + 4 * i, v, true))
  ;[0, 2, 0, Y0].forEach((v, i) => dv.setFloat32(296 + 4 * i, v, true))
  ;[0, 0, 2, Z0].forEach((v, i) => dv.setFloat32(312 + 4 * i, v, true))
  'n+1\0'.split('').forEach((c, i) => dv.setUint8(344 + i, c.charCodeAt(0)))
  new Float32Array(buf, 352, data.length).set(data)
  return new Uint8Array(buf)
}
