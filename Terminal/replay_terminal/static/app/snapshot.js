// Layout screenshot: the whole workspace (top bar, every panel, every chart) as ONE PNG, with no library and no network.
// The page is cloned with every element's computed style written inline, each <canvas> becomes an <img> of its pixels, and the
// clone is drawn through an SVG <foreignObject> onto a canvas. Pseudo-elements (a few dockview icons) and scrolled-out rows of a
// table are not captured: you get what is on screen. Floating panels and popovers are included if they are open.

const SKIP = new Set(['SCRIPT', 'STYLE', 'LINK', 'NOSCRIPT']);

function inlineStyles(src, dst) {
  const cs = getComputedStyle(src);
  let css = '';                                                    // (Chrome returns an empty cssText for computed styles, so every property is copied)
  for (let i = 0; i < cs.length; i++) { const p = cs[i]; css += `${p}:${cs.getPropertyValue(p)};`; }
  dst.style.cssText = css;
  const t = src.tagName;
  if (t === 'CANVAS') return;
  if (t === 'INPUT') {
    if (src.type === 'checkbox' || src.type === 'radio') { if (src.checked) dst.setAttribute('checked', ''); else dst.removeAttribute('checked'); }
    else dst.setAttribute('value', src.value);
  } else if (t === 'TEXTAREA') dst.textContent = src.value;
  else if (t === 'SELECT') { [...dst.options].forEach((o, i) => { if (i === src.selectedIndex) o.setAttribute('selected', ''); else o.removeAttribute('selected'); }); }
  const sk = [...src.children], dk = [...dst.children];
  for (let i = 0; i < sk.length; i++) {
    if (SKIP.has(dk[i].tagName)) { dk[i].remove(); continue; }
    inlineStyles(sk[i], dk[i]);
  }
}

function swapCanvases(src, dst) {
  const sc = [...src.querySelectorAll('canvas')], dc = [...dst.querySelectorAll('canvas')];
  sc.forEach((c, i) => {
    const img = document.createElement('img');
    try { img.src = c.toDataURL('image/png'); } catch (e) { return; }
    img.style.cssText = dc[i].style.cssText; img.width = c.clientWidth; img.height = c.clientHeight;
    dc[i].replaceWith(img);
  });
}

/** Render the current page to a PNG. Resolves {blob, width, height}. `scale` defaults to the device pixel ratio. */
export async function layoutPNG(scale = window.devicePixelRatio || 1) {
  const root = document.body, W = window.innerWidth, H = window.innerHeight;
  const clone = root.cloneNode(true);
  inlineStyles(root, clone);
  swapCanvases(root, clone);
  clone.style.margin = '0'; clone.style.width = W + 'px'; clone.style.height = H + 'px';
  const xhtml = new XMLSerializer().serializeToString(clone);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}"><foreignObject x="0" y="0" width="${W}" height="${H}">${xhtml}</foreignObject></svg>`;
  const img = new Image();
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  await img.decode();
  const cv = document.createElement('canvas'); cv.width = Math.round(W * scale); cv.height = Math.round(H * scale);
  const ctx = cv.getContext('2d'); ctx.fillStyle = getComputedStyle(document.body).backgroundColor || '#0b0e14'; ctx.fillRect(0, 0, cv.width, cv.height);
  ctx.scale(scale, scale); ctx.drawImage(img, 0, 0, W, H);
  const blob = await new Promise((res, rej) => cv.toBlob((b) => (b ? res(b) : rej(new Error('canvas export failed (tainted?)'))), 'image/png'));
  return { blob, width: cv.width, height: cv.height };
}

export async function downloadLayoutPNG(name = 'replay_terminal') {
  const { blob } = await layoutPNG();
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${name}_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.png`; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
  return blob.size;
}
