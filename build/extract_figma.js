// Runs inside Figma (via the Figma MCP `use_figma` tool) on file k5UwvUmu7n2zm5FsnZ8JGs.
// Exports the parts listed in RUN, one after another, and stops before the tool's time limit;
// the result says which parts are done. Run it again with the rest in RUN.
// Each run adds to the temp page "_web export (temp)":
//   - atlas frames "atlas <PART> <n>" (2x PNG export settings) with every screen background
//     (interactive parts and live texts hidden) and every state of every interactive component,
//   - text layers "manifest <PART> <n>" holding the part's flow data as JSON (SVG export, live text).
// Then: download atlases as build/atlas_<PART>_<n>.png and manifests as build/manifest_<PART>_<n>.svg,
// run `python build/build.py`, and delete the temp page.
const PARTS = {
  onboarding: { frames: ['19:587', '20:2823', '19:1109', '19:1185', '19:1262', '19:1334', '19:1406', '19:1479', '20:2420', '20:3467'] },
  hub: { section: '357:1516' }, unity: { section: '535:4805' }, l1: { section: '189:1513' }, l3: { section: '381:2102' },
  m2: { section: '188:1513' }, mw5: { section: '229:1516' }, mw4: { section: '329:1513' },
  rev: { section: '723:8487' }, // Simone's feedback: new screens + v2 copies to compare
  v2: { section: '915:9235' }, // Simone 26.11 fixes as v2 copies (now in the flow)
  dl: { section: '945:10911' }, // Drehbuch lines: L3-19v2, M5-03v2/b/c, L3-20v2, L3-21v2 goal paths
  map: { section: '986:11247' }, // HUB-MAP v3: gate closed / gate ready / gate opening + HUB-MW mountain world (Simone 26.11)
};
const RUN = ['onboarding', 'rev', 'v2', 'dl'];
// true: only refresh the flow data (links, speech) of a part whose art is unchanged; download just the manifest
const MANIFEST_ONLY = false;

let tmp = figma.root.children.find(p => p.name === '_web export (temp)');
if (!tmp) { tmp = figma.createPage(); tmp.name = '_web export (temp)'; }
async function exportPart(PART) {
for (const n of [...tmp.children]) if (n.name.startsWith('atlas ' + PART + ' ') || n.name.startsWith('manifest ' + PART + ' ')) n.remove();
const cfg = PARTS[PART];
const sec = cfg.section ? await figma.getNodeByIdAsync(cfg.section) : null;
// sections can also hold later copies of the same screens (e.g. a duplicated lesson) — keep the first frame of each name
const seen = new Set();
const scope = sec ? sec.children.filter(c => c.type === 'FRAME' && !/^notes/.test(c.name) && c.width >= 700 && !seen.has(c.name) && seen.add(c.name)) : [];
for (const id of cfg.frames || []) scope.push(await figma.getNodeByIdAsync(id));
const baseX = Object.keys(PARTS).indexOf(PART) * 20000;
const atlases = []; let A = null, cx = 0, cy = 0, rowH = 0; const MAXW = 2000, MAXH = 2000; const cells = {}; let cellN = 0;
function newAtlas() { if (MANIFEST_ONLY) { A = { appendChild: (n) => n.remove() }; atlases.push(A); cx = 0; cy = 0; rowH = 0; return; } A = figma.createFrame(); tmp.appendChild(A); A.name = 'atlas ' + PART + ' ' + atlases.length; A.fills = []; A.clipsContent = true; A.x = baseX + atlases.length * 2200; A.y = 0; A.resize(MAXW, MAXH); atlases.push(A); cx = 0; cy = 0; rowH = 0; }
function place(node, pad) {
  const w = Math.ceil(node.width) + pad * 2, h = Math.ceil(node.height) + pad * 2;
  if (!A) newAtlas(); if (cx + w > MAXW) { cx = 0; cy += rowH + 4; rowH = 0; } if (cy + h > MAXH) newAtlas();
  if (!MANIFEST_ONLY) { A.appendChild(node); node.x = cx + pad; node.y = cy + pad; } else node.remove(); const key = PART + '_' + (cellN++); cells[key] = [atlases.length - 1, cx, cy, w, h, pad]; cx += w + 4; rowH = Math.max(rowH, h); return key;
}
const ca = a => { const o = { type: a.type }; if (a.destinationId) o.d = a.destinationId; if (a.navigation) o.nav = a.navigation; if (a.transition) o.tr = [a.transition.type, +(a.transition.duration || 0).toFixed(2)]; if (a.variableId) { o.vid = a.variableId; o.vv = a.variableValue; } if (a.conditionalBlocks) o.cb = a.conditionalBlocks.map(b => ({ c: b.condition, a: b.actions.map(ca) })); return o; };
const ser = n => (n.reactions || []).map(r => ({ t: r.trigger && r.trigger.type, to: r.trigger && r.trigger.timeout != null ? +r.trigger.timeout.toFixed(2) : undefined, a: (r.actions || [r.action]).filter(Boolean).map(ca) }));
const R1 = v => Math.round(v * 10) / 10;
const rel = (n, root) => { const a = n.absoluteBoundingBox, b = root.absoluteBoundingBox; return [R1(a.x - b.x), R1(a.y - b.y), R1(a.width), R1(a.height)]; };
const pathOf = (n, root) => { const p = []; while (n !== root) { p.unshift(n.parent.children.indexOf(n)); n = n.parent; } return p; };
const byPath = (root, p) => { let n = root; for (const i of p) n = n.children[i]; return n; };
const hex = c => '#' + [c.r, c.g, c.b].map(v => Math.round(v * 255).toString(16).padStart(2, '0')).join('');
const icache = new Map();
async function variantsOf(inst) { const m = await inst.getMainComponentAsync(); if (!m) return null; const set = m.parent && m.parent.type === 'COMPONENT_SET' ? m.parent : null; return { m, set, vs: set ? set.children : [m] }; }
async function isInteractive(inst, depth = 0) {
  const o = await variantsOf(inst); if (!o) return false; const k = (o.set || o.m).id; if (icache.has(k)) return icache.get(k); icache.set(k, false); let r = false;
  for (const v of o.vs) { if (v.reactions && v.reactions.length) { r = true; break; } if (v.findAll(n => n.reactions && n.reactions.length).length) { r = true; break; } if (depth < 3) for (const ni of v.findAll(n => n.type === 'INSTANCE')) if (await isInteractive(ni, depth + 1)) { r = true; break; } if (r) break; }
  icache.set(k, r); return r;
}
let uid = 0;
async function collect(root) {
  const hot = [], layers = [], replays = [], hide = [], vt = [], vis = [];
  const visit = async (n, onlyWhile) => {
    if (n !== root) {
      // layers whose visibility is bound to a prototype variable (e.g. the map clouds) become a second picture of the screen;
      // tap spots inside them only work while that variable is true
      if (!onlyWhile && n.boundVariables && n.boundVariables.visible) {
        const vid = n.boundVariables.visible.id;
        vis.push({ n: n.name, vid, path: pathOf(n, root) }); hide.push(pathOf(n, root));
        if ('children' in n) for (const c of n.children) await visit(c, vid);
        return;
      }
      if (n.visible === false) return;
      if (n.type === 'INSTANCE' && (boundProp(n) || await isInteractive(n))) { layers.push(await buildLayer(n, root)); hide.push(pathOf(n, root)); return; }
      if (n.reactions && n.reactions.length) hot.push(Object.assign({ b: rel(n, root), r: ser(n), n: n.name.slice(0, 60) }, onlyWhile ? { vid: onlyWhile } : {}));
      if (/^🔊/.test(n.name)) { replays.push({ b: rel(n, root), text: n.name.replace(/^🔊\s*replay\s*·\s*/, '') }); return; }
      if (n.type === 'TEXT' && n.boundVariables && n.boundVariables.characters && n.fontName !== figma.mixed) {
        const f = n.fills && n.fills[0]; vt.push({ b: rel(n, root), vid: n.boundVariables.characters.id, fs: n.fontSize, fam: n.fontName.family, sty: n.fontName.style, col: f && f.color ? hex(f.color) : '#000000', al: n.textAlignHorizontal });
        hide.push(pathOf(n, root)); return;
      }
    }
    if ('children' in n) for (const c of n.children) await visit(c, onlyWhile);
  };
  await visit(root); return { hot, layers, replays, hide, vt, vis };
}
// a variant property bound to a prototype variable, e.g. the M5 worry picture: { p: property name, vid }
function boundProp(n) { const cp = n.componentProperties || {}; for (const [p, d] of Object.entries(cp)) if (d.type === 'VARIANT' && d.boundVariables && d.boundVariables.value) return { p, vid: d.boundVariables.value.id }; return null; }
async function buildLayer(inst, root) {
  const o = await variantsOf(inst); const L = { k: PART + 'L' + (uid++), n: inst.name, b: rel(inst, root), cur: o.m.id, v: {} };
  const bp = boundProp(inst); if (bp) L.bind = bp;
  for (const v of o.vs) {
    const info = await collect(v);
    // a variable-bound instance would render its bound value in every clone, so bound layers use a fresh instance per variant
    const c = bp ? v.createInstance() : inst.clone(); tmp.appendChild(c); if (o.set && !bp) c.swapComponent(v);
    for (const p of info.hide) { try { byPath(c, p).visible = false; } catch (e) {} }
    const img = place(c, 16);
    const e = { n: v.name, img, w: R1(v.width), h: R1(v.height) }; if (bp && v.variantProperties) e.pv = v.variantProperties[bp.p]; if (info.hot.length) e.hot = info.hot; if (info.layers.length) e.layers = info.layers; if (info.replays.length) e.rep = info.replays; if (info.vt.length) e.vt = info.vt; const r = ser(v); if (r.length) e.r = r; L.v[v.id] = e;
  }
  return L;
}
const screens = {};
for (const s of scope) {
  const info = await collect(s); const c = s.clone();
  const unbind = (n) => { if (n.boundVariables && n.boundVariables.visible) n.setBoundVariable('visible', null); return n; };
  for (const p of info.hide) { try { unbind(byPath(c, p)).visible = false; } catch (e) {} }
  const img = place(c, 0);
  // the whole screen again with the variable-bound layer shown (it may sit under other art, so it can't be a separate overlay)
  for (const v of info.vis) {
    const c2 = s.clone();
    for (const p of info.hide) { if (p.join() !== v.path.join()) { try { unbind(byPath(c2, p)).visible = false; } catch (e) {} } }
    unbind(byPath(c2, v.path)).visible = true;
    v.img = place(c2, 0); v.b = [0, 0, s.width, s.height]; delete v.path;
  }
  // Bobby's line: the German quotes („…“) in the screen's "subtitle (when on)" note
  const key = s.name.split(' ')[0]; const nf = (sec || s.parent).children.find(c => c.name === 'notes · ' + key); let speech = null;
  if (nf) { const lines = nf.findAll(t => t.type === 'TEXT').map(t => t.characters).filter(t => /subtitle/i.test(t) && /„/.test(t)); if (lines.length) { const m = lines[0].match(/„([^“]+)“/g); speech = m ? m.map(x => x.slice(1, -1)).join(' ') : null; } }
  screens[s.id] = { n: s.name, w: s.width, h: s.height, img, hot: info.hot, layers: info.layers, rep: info.replays, vt: info.vt, r: ser(s), speech, part: PART };
  if (info.vis.length) screens[s.id].vis = info.vis;
}
for (const a of MANIFEST_ONLY ? [] : atlases) { let mw = 0, mh = 0; for (const ch of a.children) { mw = Math.max(mw, ch.x + ch.width + 16); mh = Math.max(mh, ch.y + ch.height + 16); } a.resize(Math.min(MAXW, Math.ceil(mw)), Math.min(MAXH, Math.ceil(mh))); a.exportSettings = [{ format: 'PNG', constraint: { type: 'SCALE', value: 2 } }]; }
const json = JSON.stringify({ part: PART, atlases: atlases.length, cells, screens });
await figma.loadFontAsync({ family: 'Inter', style: 'Regular' });
const CH = 50000; const chunks = [];
for (let i = 0; i * CH < json.length; i++) {
  const t = figma.createText(); tmp.appendChild(t); t.name = 'manifest ' + PART + ' ' + i; t.x = baseX; t.y = -400 - i * 40; t.characters = json.slice(i * CH, (i + 1) * CH);
  t.textAutoResize = 'WIDTH_AND_HEIGHT'; t.exportSettings = [{ format: 'SVG', svgOutlineText: false, svgIdAttribute: false, svgSimplifyStroke: true }]; chunks.push(t.id);
}
return { part: PART, screens: Object.keys(screens).length, cells: cellN, atlases: MANIFEST_ONLY ? atlases.length : atlases.map(a => a.id), manifests: chunks };
}
const t0 = Date.now(), done = [];
for (const p of RUN) { if (done.length && Date.now() - t0 > 60000) break; done.push(await exportPart(p)); }
return { page: tmp.id, seconds: Math.round((Date.now() - t0) / 1000), done };
