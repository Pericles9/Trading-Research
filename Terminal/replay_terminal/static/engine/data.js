// Data layer: decode packed column buffers and keep two LOD buffers per series.
//   coarse = whole-session overview, fetched once, so zooming out is instant and never blank;
//   detail = what the current view needs (+ one viewport of margin each side), refetched as the view moves.
const DT = { '<f8': Float64Array, '<f4': Float32Array, '<u4': Uint32Array, '<i4': Int32Array, '<i2': Int16Array,
  '|u1': Uint8Array, '|i1': Int8Array, '<u8': BigUint64Array, '<i8': BigInt64Array };

export function decode(buf) {
  const hl = new DataView(buf).getUint32(0, true);
  const hdr = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, hl)));
  const base = 4 + hl, a = {};
  for (const c of hdr.columns) a[c.name] = new DT[c.dtype](buf, base + c.offset, c.length);
  return { hdr, a, bytes: buf.byteLength };
}

export class LodSource {
  /** @param {(kind:string, params:object)=>string} urlFor */
  constructor(kind, urlFor) {
    this.kind = kind; this.urlFor = urlFor;
    this.coarse = null; this.detail = null;
    this.seqs = { coarse: 0, detail: 0 }; this.ctrls = { coarse: null, detail: null }; this.seq = 0; this.pending = 0;
    this.lastFetchMs = 0; this.nFetch = 0; this.lastBytes = 0;
  }
  reset() { this.abort(); this.coarse = null; this.detail = null; }
  abort() { for (const k of ['coarse', 'detail']) { if (this.ctrls[k]) this.ctrls[k].abort(); this.ctrls[k] = null; this.seqs[k]++; } }

  /** Resolves to the decoded buffer, or null if superseded/aborted. A newer request of the SAME role ('coarse' |
   *  'detail') cancels the older one; the two roles never cancel each other (a detail request must not kill the overview). */
  async fetch(params, role = 'detail') {
    const seq = ++this.seqs[role]; this.seq++;
    if (this.ctrls[role]) this.ctrls[role].abort();
    const ctrl = this.ctrls[role] = new AbortController();
    this.pending++;
    const t = performance.now();
    try {
      const r = await fetch(this.urlFor(this.kind, { ...params, seq }), { signal: ctrl.signal });
      if (!r.ok) throw new Error(`${this.kind} ${r.status}`);
      const buf = await r.arrayBuffer();
      if (seq !== this.seqs[role]) return null;
      this.lastFetchMs = performance.now() - t; this.nFetch++; this.lastBytes = buf.byteLength;
      const d = decode(buf);
      d.reqSpan = params.t1 - params.t0;
      return d;
    } catch (e) {
      if (e.name === 'AbortError') return null;
      throw e;
    } finally { this.pending--; }
  }
  get inflight() { return this.pending > 0; }
}
