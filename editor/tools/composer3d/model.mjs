export const clone = value => JSON.parse(JSON.stringify(value));
export const finite = (value, fallback = 0) => Number.isFinite(Number(value)) ? Number(value) : fallback;
export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const vec = (v, fallback) => fallback.map((n, i) => finite(v?.[i], n));
export function pose(value, camera = false) {
  const p = {pos: vec(value?.pos, camera ? [5,3,7] : [0,.6,0])};
  if (camera) { p.target = vec(value?.target, [0,1,0]); p.fov = clamp(finite(value?.fov,45),10,120); }
  else { p.rot = vec(value?.rot,[0,0,0]); p.scl = vec(value?.scl,[1,1,1]); }
  return p;
}
export function normalize(value) {
  const d = value || {};
  const keys = (list, camera) => (Array.isArray(list) ? list : []).filter(k => Number.isFinite(+k.t)).map(k => ({...pose(k,camera),t:Math.max(0,+k.t),ease:['linear','hold','smooth'].includes(k.ease)?k.ease:'smooth'})).sort((a,b)=>a.t-b.t);
  const objects = (Array.isArray(d.objects) ? d.objects : []).slice(0,100).map((o,i)=>({
    ...o, ...pose(o), id:String(o.id || `object-${i}`), name:String(o.name || 'Object'),
    kind:['box','sphere','model','image','scene'].includes(o.kind)?o.kind:'box',
    color:/^#[0-9a-f]{6}$/i.test(o.color)?o.color:'#71b7a4', visible:o.visible!==false,
    clip:finite(o.clip,0), speed:clamp(finite(o.speed,1),0,4), keys:keys(o.keys,false),
  }));
  return {v:1,duration:clamp(finite(d.duration,5),1,15),fps:[24,30].includes(+d.fps)?+d.fps:24,
    width:clamp(Math.round(finite(d.width,1280)/2)*2,240,1920),height:clamp(Math.round(finite(d.height,720)/2)*2,240,1920),
    background:/^#[0-9a-f]{6}$/i.test(d.background)?d.background:'#252b38', light:clamp(finite(d.light,3),0,6),fill:clamp(finite(d.fill,1),0,3),ground:d.ground!==false,
    camera:{...pose(d.camera,true),keys:keys(d.camera?.keys,true)},objects};
}
export function sample(entity, t, camera = false) {
  const ks = entity.keys || [];
  if (!ks.length) return pose(entity,camera);
  if (t <= ks[0].t) return pose(ks[0],camera);
  if (t >= ks.at(-1).t) return pose(ks.at(-1),camera);
  const b = ks.findIndex(k=>k.t>t), a = ks[b-1], z = ks[b];
  let f = (t-a.t)/(z.t-a.t);
  if (a.ease==='hold') f=0; else if(a.ease!=='linear') f=f*f*(3-2*f);
  const p = pose(a,camera), q = pose(z,camera);
  for (const key of Object.keys(p)) {
    if (Array.isArray(p[key])) p[key]=p[key].map((v,i)=>v+(q[key][i]-v)*f);
    else p[key]+= (q[key]-p[key])*f;
  }
  return p;
}
export function putKey(entity, t, value, ease='smooth') {
  entity.keys=(entity.keys || []).filter(k=>Math.abs(k.t-t)>.0001);
  entity.keys.push({...clone(value),t,ease}); entity.keys.sort((a,b)=>a.t-b.t);
}
export function frames(d) { return Math.round(d.duration*d.fps); }
