// Layout QA for a page: horizontal spill, text overlapping text, elements off screen.
window.__qa = function () {
  const W = innerWidth, out = { width: W, spill: document.documentElement.scrollWidth - W, offscreen: [], overlaps: [] };
  const hiddenUp = (el) => { for (let e = el; e && e !== document.body; e = e.parentElement) {
    const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) return true; } return false; };
  const skip = (el) => el.closest('.drift,.ink,[aria-hidden="true"],canvas,.pill,svg,[hidden]') || hiddenUp(el);
  const leaves = [...document.querySelectorAll('body *')].filter((el) =>
    [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && el.getClientRects().length && !skip(el));
  const boxes = leaves.map((el) => [...el.getClientRects()].filter((r) => r.width > 1 && r.height > 1));
  leaves.forEach((el, i) => boxes[i].forEach((r) => {
    if (r.right > W + 1 || r.left < -1) out.offscreen.push((el.className || el.tagName) + ': ' + el.textContent.trim().slice(0, 30));
  }));
  for (let i = 0; i < leaves.length; i++) for (let j = i + 1; j < leaves.length; j++) {
    if (leaves[i].contains(leaves[j]) || leaves[j].contains(leaves[i])) continue;
    hit: for (const r of boxes[i]) for (const q of boxes[j]) {
      const x = Math.min(r.right, q.right) - Math.max(r.left, q.left), y = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
      if (x > 3 && y > 3) { out.overlaps.push(leaves[i].textContent.trim().slice(0, 25) + ' / ' + leaves[j].textContent.trim().slice(0, 25)); break hit; }
    }
  }
  out.offscreen = [...new Set(out.offscreen)].slice(0, 6); out.overlaps = out.overlaps.slice(0, 6);
  return out;
};
