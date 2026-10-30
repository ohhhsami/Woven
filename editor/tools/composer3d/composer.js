import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { TransformControls } from 'three/addons/controls/TransformControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { normalize, pose, sample, putKey, clone, clamp, frames } from './model.mjs';

const $ = id => document.getElementById(id), query = new URLSearchParams(location.search);
const nodeId = query.get('nodeId') || '', project = query.get('project') || '', renderOnly = query.get('render')==='1';
if(renderOnly) document.body.classList.add('render-only');
let doc=normalize(), selected='camera', tab='scene', shotView=renderOnly, time=0, playing=false, rendering=false, initialized=false;
let renderSnapshot='', wired=[], pending=Promise.resolve(), loadGeneration=0, lastTick=0, dragBefore=null;
const past=[],future=[],entries=new Map(),uploads=new Map();
function post(type,data={}) { if(nodeId && parent!==window) parent.postMessage({type:'c3d:'+type,nodeId,...data},location.origin); }
// Panel extents are iframe CSS pixels; the host converts them at graph zoom.
function reportPanels(){
  if(renderOnly)return;
  const floating=document.body.classList.contains('detached-panels');
  const extent=(id,dimension)=>{const size=$(id)[dimension];return size?size+8:0;};
  const panelL=floating?extent('objectsPanel','offsetWidth'):0;
  const panelR=floating?extent('inspector','offsetWidth'):0;
  const hosted=parent!==window && !!nodeId;
  const panelT=floating?extent('topbar','offsetHeight')+(hosted?30*WovenNodeControls.chromeZoom:0):0;
  const layout={panelL,panelR,panelT,panelB:0};
  for(const [key,value] of Object.entries(layout))document.body.style.setProperty('--panel-'+key.slice(5).toLowerCase(),value+'px');
  post('panels',layout);
}
function setSelected(value){
  if(renderOnly)return;
  document.body.classList.toggle('detached-panels',!!value);
  reportPanels();
}
const panelObserver=new ResizeObserver(reportPanels);
if(!renderOnly)for(const id of ['topbar','objectsPanel','inspector'])panelObserver.observe($(id));
window.addEventListener('resize',reportPanels);
document.addEventListener('pointerdown',e=>{
  if(document.body.classList.contains('detached-panels') && !e.target.closest('#coreCanvas,[data-float-panel],.wn-menu'))post('deselect');
},true);
function notice(message) { $('notice').textContent=message; $('notice').hidden=false; }
function clearNotice(){ $('notice').hidden=true; }
function urlFor(path) {
  if(/^(data:|blob:|https?:)/.test(path)) return path;
  const url=new URL(path.startsWith('/')?path:'/'+path,location.origin);
  if(project) url.searchParams.set('project',project);
  return url.href;
}
function history(before){if(JSON.stringify(before)===JSON.stringify(doc))return;past.push(before);if(past.length>50)past.shift();future.length=0;}
function changed(before){ if(before)history(before);post('state',{state:clone(doc)});$('saveStatus').textContent='Scene updated';$('renderStatus').textContent='Scene changed. Render again to update the video.'; refreshUI(); }
async function restore(value){doc=normalize(value);time=Math.min(time,doc.duration);if(!doc.objects.some(o=>o.id===selected))selected='camera';await syncScene();refreshUI();seek(time);}
async function undo(redo=false){const from=redo?future:past,to=redo?past:future;if(!from.length)return;to.push(clone(doc));await restore(from.pop());changed();}

const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
renderer.setPixelRatio(renderOnly?1:Math.min(devicePixelRatio,2));renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;
renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.outputColorSpace=THREE.SRGBColorSpace;
$('stage').append(renderer.domElement);renderer.domElement.tabIndex=0;
const scene=new THREE.Scene(), pmrem=new THREE.PMREMGenerator(renderer), room=new RoomEnvironment();
const env=pmrem.fromScene(room,.04);scene.environment=env.texture;room.dispose();pmrem.dispose();
const editCamera=new THREE.PerspectiveCamera(45,1,.01,1000);editCamera.position.set(6,4,8);
const camera=new THREE.PerspectiveCamera(45,doc.width/doc.height,.01,1000);
const orbit=new OrbitControls(editCamera,renderer.domElement);orbit.target.set(0,1,0);orbit.enableDamping=true;
const gizmo=new TransformControls(editCamera,renderer.domElement);gizmo.setSize(.8);scene.add(gizmo);
const keyLight=new THREE.DirectionalLight(0xfff2de,3);keyLight.position.set(4,7,5);keyLight.castShadow=true;keyLight.shadow.mapSize.set(1024,1024);keyLight.shadow.camera.left=-12;keyLight.shadow.camera.right=12;keyLight.shadow.camera.top=12;keyLight.shadow.camera.bottom=-12;keyLight.shadow.bias=-.0002;scene.add(keyLight);
const fillLight=new THREE.HemisphereLight(0xc1d8ff,0x3d4650,1);scene.add(fillLight);
const floor=new THREE.Mesh(new THREE.PlaneGeometry(200,200),new THREE.MeshStandardMaterial({color:0x484f5a,roughness:.85}));floor.rotation.x=-Math.PI/2;floor.receiveShadow=true;scene.add(floor);
const grid=new THREE.GridHelper(20,20,0x677080,0x414958);grid.position.y=.002;scene.add(grid);
const ray=new THREE.Raycaster(),mouse=new THREE.Vector2(),loader=new GLTFLoader();
const loadingErrors=new Map();
function dispose(root){root.traverse(o=>{o.geometry?.dispose();const mats=Array.isArray(o.material)?o.material:[o.material];for(const m of mats){if(!m)continue;for(const v of Object.values(m))if(v?.isTexture)v.dispose();m.dispose();}});}
async function loadModel(source){return loader.loadAsync(urlFor(source));}
async function loadNative(source){
  const res=await fetch(urlFor(source),{cache:'no-store'});if(!res.ok)throw Error('Scene could not be loaded');const s=await res.json();
  if(s.modelPath)return loadModel(s.modelPath);
  // Older native scenes have no mesh snapshot. Their primitive parts remain usable.
  const root=new THREE.Group();
  const geometries={box:()=>new THREE.BoxGeometry(1,1,1),sphere:()=>new THREE.SphereGeometry(.6,32,24),cylinder:()=>new THREE.CylinderGeometry(.5,.5,1,32),cone:()=>new THREE.ConeGeometry(.6,1.2,32),torus:()=>new THREE.TorusGeometry(.6,.2,16,48),torusknot:()=>new THREE.TorusKnotGeometry(.5,.15,80,12),icosahedron:()=>new THREE.IcosahedronGeometry(.7,1),pyramid:()=>new THREE.ConeGeometry(.7,1.2,4)};
  for(const part of s.objects||[]){if(!geometries[part.kind]||part.svgText||part.text3d||part.deform||s.rig||s.blob)throw Error('Open this scene in the 3D editor and publish its model first.');const mesh=new THREE.Mesh(geometries[part.kind](),new THREE.MeshPhysicalMaterial({color:part.color||'#aaaaaa',roughness:part.rough??.4,metalness:part.metal??0,transmission:part.trans??0}));mesh.position.fromArray(part.pos||[0,0,0]);mesh.rotation.fromArray([...(part.rot||[0,0,0]),'XYZ']);mesh.scale.fromArray(part.scl||[1,1,1]);root.add(mesh);}
  return {scene:root,animations:[]};
}
async function buildEntry(o){
  const root=new THREE.Group();root.name=o.id;let content,clips=[];
  if(o.kind==='model'||o.kind==='scene'){const versioned=o.revision?urlFor(o.src)+(urlFor(o.src).includes('?')?'&':'?')+'v='+encodeURIComponent(o.revision):o.src;const g=await(o.kind==='scene'?loadNative(versioned):loadModel(versioned));content=g.scene;clips=g.animations||[];}
  else if(o.kind==='image'){const texture=await new THREE.TextureLoader().loadAsync(urlFor(o.src));texture.colorSpace=THREE.SRGBColorSpace;const ratio=texture.image.width/texture.image.height;content=new THREE.Mesh(new THREE.PlaneGeometry(2*ratio,2),new THREE.MeshBasicMaterial({map:texture,transparent:true,alphaTest:.01,side:THREE.DoubleSide}));}
  else content=new THREE.Mesh(o.kind==='sphere'?new THREE.SphereGeometry(.6,32,24):new THREE.BoxGeometry(1,1,1),new THREE.MeshStandardMaterial({color:o.color,roughness:.35,metalness:.1}));
  root.add(content);content.traverse(n=>{if(n.isMesh){n.castShadow=true;n.receiveShadow=true;}});
  return {root,content,clips,mixer:clips.length?new THREE.AnimationMixer(content):null,clipIndex:null,signature:JSON.stringify([o.kind,o.src,o.revision]),action:null};
}
async function syncScene(){
  const generation=++loadGeneration;
  const run=async()=>{
    for(const [id,e] of entries){if(!doc.objects.some(o=>o.id===id)){scene.remove(e.root);dispose(e.root);entries.delete(id);loadingErrors.delete(id);}}
    for(const o of doc.objects){
      const sig=JSON.stringify([o.kind,o.src,o.revision]),existing=entries.get(o.id);
      if(existing?.signature===sig)continue;
      try{const next=await buildEntry(o);if(generation!==loadGeneration){dispose(next.root);return;}if(existing){scene.remove(existing.root);dispose(existing.root);}entries.set(o.id,next);scene.add(next.root);loadingErrors.delete(o.id);}
      catch(error){loadingErrors.set(o.id,error.message);notice(o.name+': '+error.message);}
    }
    if(generation===loadGeneration){select(selected);seek(time);}
  };
  pending=pending.catch(()=>{}).then(run);await pending;
}
function currentEntity(){return selected==='camera'?doc.camera:doc.objects.find(o=>o.id===selected);}
function seek(t){
  time=clamp(t,0,doc.duration);const c=sample(doc.camera,time,true);camera.position.fromArray(c.pos);camera.fov=c.fov;camera.aspect=doc.width/doc.height;camera.lookAt(new THREE.Vector3().fromArray(c.target));camera.updateProjectionMatrix();
  scene.background=new THREE.Color(doc.background);keyLight.intensity=doc.light;fillLight.intensity=doc.fill;floor.visible=doc.ground;grid.visible=doc.ground&&!shotView&&!renderOnly;
  for(const o of doc.objects){const e=entries.get(o.id);if(!e)continue;const p=sample(o,time);e.root.visible=o.visible;e.root.position.fromArray(p.pos);e.root.rotation.set(...p.rot);e.root.scale.fromArray(p.scl);if(['box','sphere'].includes(o.kind))e.content.material.color.set(o.color);
    if(e.mixer&&e.clips.length){const ci=clamp(o.clip,0,e.clips.length-1);if(e.clipIndex!==ci){e.mixer.stopAllAction();e.action=e.mixer.clipAction(e.clips[ci]);e.action.play();e.clipIndex=ci;}e.mixer.setTime(time*o.speed);}
  }
  gizmo.visible=!shotView&&!renderOnly&&selected!=='camera';orbit.enabled=!shotView&&!renderOnly&&!gizmo.dragging;
  renderer.render(scene,shotView?camera:editCamera);
  if(!renderOnly){$('scrub').value=time;$('time').value=`${time.toFixed(2)} / ${doc.duration.toFixed(2)} s`;}
}
let renderWidth=0,renderHeight=0;
function resize(){const box=$('stage').getBoundingClientRect();let w=Math.max(2,box.width),h=Math.max(2,box.height);if(shotView){const a=doc.width/doc.height;if(w/h>a)w=h*a;else h=w/a;}if(renderWidth!==Math.round(w)||renderHeight!==Math.round(h)){renderWidth=Math.round(w);renderHeight=Math.round(h);renderer.setSize(renderWidth,renderHeight);}editCamera.aspect=w/h;editCamera.updateProjectionMatrix();seek(time);}
new ResizeObserver(resize).observe($('stage'));
function select(id){selected=id;gizmo.detach();const e=entries.get(id);if(e&&!shotView)gizmo.attach(e.root);refreshUI();}
function editPose(prop,value){const entity=currentEntity();if(!entity)return;const before=clone(doc),p=sample(entity,time,selected==='camera');p[prop]=value;Object.assign(entity,p);if(entity.keys.length)putKey(entity,time,p,$('easing').value);changed(before);seek(time);}
function field(label,value,type,change){const row=document.createElement('label');row.append(document.createTextNode(label));const input=document.createElement('input');input.type=type;input.value=value;input.addEventListener('change',()=>change(type==='number'?+input.value:input.value));row.append(input);return row;}
function vectorFields(parent,label,key,value){const title=document.createElement('div');title.className='field-title';title.textContent=label;parent.append(title);const row=document.createElement('div');row.className='vector';value.forEach((v,i)=>{const input=document.createElement('input');input.type='number';input.step=key==='rot'?'5':'.1';input.value=(key==='rot'?THREE.MathUtils.radToDeg(v):v).toFixed(2);input.setAttribute('aria-label',label+' '+'XYZ'[i]);input.addEventListener('change',()=>{const val=sample(currentEntity(),time,selected==='camera')[key];val[i]=key==='rot'?THREE.MathUtils.degToRad(+input.value):+input.value;editPose(key,val);});row.append(input);});parent.append(row);}
function refreshInspector(){const el=$('selectionFields');el.replaceChildren();const entity=currentEntity();$('selectionTitle').textContent=selected==='camera'?'Camera':entity?.name||'Shot settings';if(!entity)return;const p=sample(entity,time,selected==='camera');
  if(selected!=='camera'){el.append(field('Name',entity.name,'text',v=>{const before=clone(doc);entity.name=v;changed(before);}));}
  vectorFields(el,'Position','pos',p.pos);
  if(selected==='camera'){vectorFields(el,'Look at','target',p.target);el.append(field('Field of view',p.fov,'number',v=>editPose('fov',clamp(v,10,120))));}
  else{vectorFields(el,'Rotation','rot',p.rot);vectorFields(el,'Scale','scl',p.scl);if(['box','sphere'].includes(entity.kind))el.append(field('Color',entity.color,'color',v=>{const b=clone(doc);entity.color=v;changed(b);seek(time);}));
    const entry=entries.get(selected);if(entry?.clips.length){const row=document.createElement('label');row.textContent='Animation';const select=document.createElement('select');entry.clips.forEach((c,i)=>select.add(new Option(c.name||'Clip '+(i+1),i)));select.value=entity.clip;select.onchange=()=>{const b=clone(doc);entity.clip=+select.value;changed(b);seek(time);};row.append(select);el.append(row);el.append(field('Speed',entity.speed,'number',v=>{const b=clone(doc);entity.speed=clamp(v,0,4);changed(b);seek(time);}));}
    const remove=document.createElement('button');remove.textContent='Remove object';remove.onclick=removeSelected;el.append(remove);
  }
}
function refreshKeys(){const entity=currentEntity(),keys=$('keys');keys.replaceChildren();$('trackName').textContent=selected==='camera'?'Camera':entity?.name||'Object';for(const k of entity?.keys||[]){if(k.t>doc.duration)continue;const b=document.createElement('button');b.style.left=(k.t/doc.duration*100)+'%';b.title=`Keyframe at ${k.t.toFixed(2)} s`;b.setAttribute('aria-label',b.title);b.setAttribute('aria-pressed',Math.abs(k.t-time)<.001);b.onclick=()=>{playing=false;seek(k.t);$('easing').value=k.ease;refreshKeys();refreshInspector();};keys.append(b);}}
function refreshUI(){if(renderOnly)return;const list=$('objects');list.replaceChildren();for(const o of doc.objects){const b=document.createElement('button');b.textContent=o.name;b.setAttribute('aria-pressed',selected===o.id);b.onclick=()=>select(o.id);list.append(b);} $('objectCount').textContent=doc.objects.length;$('selectCamera').setAttribute('aria-pressed',selected==='camera');$('empty').hidden=doc.objects.length>0;
  for(const k of ['duration','fps','background','light','fill'])$(k).value=doc[k];$('ground').checked=doc.ground;$('format').value=doc.width+'x'+doc.height;$('scrub').max=doc.duration;$('scrub').step=1/doc.fps;$('undo').disabled=!past.length;$('redo').disabled=!future.length;refreshInspector();refreshKeys();}
async function addObject(spec){const before=clone(doc),id=crypto.randomUUID();doc.objects.push({...pose(),color:'#71b7a4',visible:true,keys:[],clip:0,speed:1,...spec,id});selected=id;changed(before);await syncScene();refreshUI();}
function removeSelected(){if(selected==='camera')return;const before=clone(doc);doc.objects=doc.objects.filter(o=>o.id!==selected);selected='camera';changed(before);syncScene();}
function setTab(next){tab=next;document.body.dataset.tab=tab;for(const b of document.querySelectorAll('[data-tab]'))b.setAttribute('aria-selected',b.dataset.tab===tab);$('renderPanel').hidden=tab!=='render';if(tab==='timeline')setView(true);playing=false;$('play').textContent='Play';reportPanels();resize();}
function setView(shot){shotView=shot;gizmo.camera=shot?camera:editCamera;$('orbitView').setAttribute('aria-pressed',!shot);$('cameraView').setAttribute('aria-pressed',shot);select(selected);resize();}
for(const b of document.querySelectorAll('[data-tab]'))b.onclick=()=>setTab(b.dataset.tab);
$('orbitView').onclick=()=>setView(false);$('cameraView').onclick=()=>setView(true);
$('captureCamera').onclick=()=>{const before=clone(doc),p={pos:editCamera.position.toArray(),target:orbit.target.toArray(),fov:editCamera.fov};Object.assign(doc.camera,p);if(doc.camera.keys.length)putKey(doc.camera,time,p,$('easing').value);selected='camera';changed(before);setView(true);};
$('frameObject').onclick=()=>{
  const root=entries.get(selected)?.root,box=new THREE.Box3();
  if(root)box.setFromObject(root);else for(const entry of entries.values())box.expandByObject(entry.root);
  if(box.isEmpty())return;
  const center=box.getCenter(new THREE.Vector3()),radius=Math.max(.1,box.getSize(new THREE.Vector3()).length()/2);
  const angle=Math.min(THREE.MathUtils.degToRad(editCamera.fov)/2,Math.atan(Math.tan(THREE.MathUtils.degToRad(editCamera.fov)/2)*editCamera.aspect));
  const distance=radius/Math.sin(angle)*1.2,direction=editCamera.position.clone().sub(orbit.target).normalize();
  editCamera.position.copy(center).addScaledVector(direction,distance);editCamera.far=Math.max(1000,distance*10);editCamera.updateProjectionMatrix();orbit.target.copy(center);orbit.update();setView(false);
};
$('selectCamera').onclick=()=>select('camera');$('addBox').onclick=()=>addObject({kind:'box',name:'Box'});$('addSphere').onclick=()=>addObject({kind:'sphere',name:'Sphere'});
$('undo').onclick=()=>undo();$('redo').onclick=()=>undo(true);
for(const k of ['duration','fps','background','light','fill','ground','format'])$(k).onchange=()=>{const before=clone(doc);if(k==='format')[doc.width,doc.height]=$(k).value.split('x').map(Number);else doc[k]=k==='ground'?$(k).checked:k==='background'?$(k).value:+$(k).value;doc=normalize(doc);time=Math.min(time,doc.duration);changed(before);resize();};
$('play').onclick=()=>{if(time>=doc.duration)time=0;playing=!playing;$('play').textContent=playing?'Pause':'Play';lastTick=performance.now();if(!playing){refreshKeys();refreshInspector();}};
$('start').onclick=()=>{playing=false;seek(0);refreshKeys();refreshInspector();};
$('scrub').oninput=()=>{playing=false;$('play').textContent='Play';seek(+$('scrub').value);refreshKeys();};$('scrub').onchange=refreshInspector;
$('addKey').onclick=()=>{const entity=currentEntity();if(!entity)return;const before=clone(doc);putKey(entity,time,pose(selected==='camera'?sample(entity,time,true):entries.get(selected)?{pos:entries.get(selected).root.position.toArray(),rot:entries.get(selected).root.rotation.toArray().slice(0,3),scl:entries.get(selected).root.scale.toArray()}:entity,selected==='camera'),$('easing').value);changed(before);};
$('deleteKey').onclick=()=>{const entity=currentEntity();if(!entity)return;const b=clone(doc);entity.keys=entity.keys.filter(k=>Math.abs(k.t-time)>.001);changed(b);seek(time);};
$('easing').onchange=()=>{const entity=currentEntity(),k=entity?.keys.find(k=>Math.abs(k.t-time)<.001);if(!k)return;const b=clone(doc);k.ease=$('easing').value;changed(b);};
gizmo.addEventListener('mouseDown',()=>{playing=false;dragBefore=clone(doc);});
gizmo.addEventListener('objectChange',()=>{const o=currentEntity(),e=entries.get(selected);if(!o||!e||!dragBefore)return;const p={pos:e.root.position.toArray(),rot:e.root.rotation.toArray().slice(0,3),scl:e.root.scale.toArray()};Object.assign(o,p);if(o.keys.length)putKey(o,time,p,$('easing').value);});
gizmo.addEventListener('mouseUp',()=>{if(dragBefore){changed(dragBefore);dragBefore=null;}});
gizmo.addEventListener('dragging-changed',e=>{orbit.enabled=!e.value&&!shotView;});
let downPoint=null;renderer.domElement.addEventListener('pointerdown',e=>{downPoint=[e.clientX,e.clientY];});
renderer.domElement.addEventListener('pointerup',e=>{if(shotView||gizmo.axis||!downPoint||Math.hypot(e.clientX-downPoint[0],e.clientY-downPoint[1])>4)return;const b=renderer.domElement.getBoundingClientRect();mouse.set((e.clientX-b.left)/b.width*2-1,-(e.clientY-b.top)/b.height*2+1);ray.setFromCamera(mouse,editCamera);const hit=ray.intersectObjects([...entries.values()].map(e=>e.root),true)[0];if(hit){let root=hit.object;while(root.parent&&root.parent!==scene)root=root.parent;select(root.name);}});
window.addEventListener('keydown',e=>{if(e.target.closest('input,select,textarea'))return;if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){e.preventDefault();undo(e.shiftKey);}else if(e.key==='Escape'&&dragBefore){restore(dragBefore);dragBefore=null;}else if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();removeSelected();}else if(e.code==='Space'){e.preventDefault();$('play').click();}else if(!e.metaKey&&!e.ctrlKey){const mode={w:'translate',e:'rotate',r:'scale'}[e.key.toLowerCase()];if(mode)gizmo.setMode(mode);}});

function wireAssets(content){
  wired=(content||[]).map(a=>{const u=new URL(a.url,location.origin);return {...a,url:u.origin===location.origin&&u.pathname.startsWith('/source/')?decodeURIComponent(u.pathname.slice(1)):a.url};}).filter(a=>['3d','scene','image','svg','glb-import'].includes(a.kind)||/\.(glb|gltf|scene\.json)(\?|$)/i.test(a.url));
  const list=$('assets');list.replaceChildren();for(const a of wired){const b=document.createElement('button');b.textContent='+ '+a.label;b.title='Add linked asset';b.onclick=()=>addObject({name:a.label,kind:/\.scene\.json(\?|$)/i.test(a.url)?'scene':/\.(glb|gltf)(\?|$)/i.test(a.url)||a.kind==='3d'?'model':'image',src:a.url,sourceId:a.id,revision:a.revision});list.append(b);}
  let updated=false;for(const o of doc.objects){const a=wired.find(a=>a.id===o.sourceId);if(a&&(o.src!==a.url||o.revision!==a.revision)){o.src=a.url;o.revision=a.revision;updated=true;}}
  if(updated){changed();syncScene();}
}
function dataUrl(blob){return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=()=>reject(Error('Could not read file'));r.readAsDataURL(blob);});}
async function storeFile(blob,name){if(blob.size>11.5*1024*1024)throw Error('Use a model or image smaller than 11.5 MB for direct import. Larger project assets can be wired in.');if(!nodeId)throw Error('Add this composer to the workflow canvas to save imported files.');const requestId=crypto.randomUUID();const payload=await dataUrl(blob);return new Promise((resolve,reject)=>{const timeout=setTimeout(()=>{uploads.delete(requestId);reject(Error('Import save timed out'));},60000);uploads.set(requestId,{resolve,reject,timeout});post('upload',{requestId,name,dataUrl:payload});});}
async function importFiles(files){
  const all=[...files],resources=new Map(all.map(f=>[f.name,f])),companions=new Set();
  for(const f of all.filter(f=>/\.gltf$/i.test(f.name))){try{const gltf=JSON.parse(await f.text());for(const part of [...(gltf.buffers||[]),...(gltf.images||[])])if(part.uri&&!part.uri.startsWith('data:'))companions.add(decodeURIComponent(part.uri.split('/').pop()));}catch(error){notice('Invalid glTF file: '+f.name);return;}}
  for(const f of all){if(companions.has(f.name))continue;try{clearNotice();let blob=f,name=f.name,kind=/\.(glb|gltf)$/i.test(name)?'model':'image';if(!/\.(glb|gltf|png|jpe?g|webp|svg)$/i.test(name))continue;
    if(/\.gltf$/i.test(name)){const urls=[],manager=new THREE.LoadingManager();manager.setURLModifier(url=>{const key=decodeURIComponent(url.split('/').pop());const file=resources.get(key);if(!file){if(url.startsWith('data:'))return url;throw Error('Missing glTF resource: '+key+'. Select it together with the glTF file.');}const u=URL.createObjectURL(file);urls.push(u);return u;});try{const gltf=await new GLTFLoader(manager).parseAsync(await f.text(),'');const bytes=await new GLTFExporter().parseAsync(gltf.scene,{binary:true,animations:gltf.animations});blob=new Blob([bytes],{type:'model/gltf-binary'});name=name.replace(/\.gltf$/i,'.glb');}finally{urls.forEach(u=>URL.revokeObjectURL(u));}}
    const src=await storeFile(blob,name);await addObject({kind,name:f.name,src});
  }catch(e){notice(e.message);}}
}
$('importFile').onclick=()=>$('files').click();$('files').onchange=async()=>{await importFiles($('files').files);$('files').value='';};
$('viewport').ondragover=e=>{e.preventDefault();};$('viewport').ondrop=e=>{e.preventDefault();importFiles(e.dataTransfer.files);};
$('renderButton').onclick=async()=>{if(rendering)return;if(!nodeId)return notice('Add this composer to the workflow canvas to render a video.');await pending;if(loadingErrors.size)return notice('Fix the missing scene assets before rendering.');rendering=true;playing=false;$('renderButton').disabled=true;$('renderStatus').textContent=`Rendering ${frames(doc)} frames. This may take a minute.`;renderSnapshot=JSON.stringify(doc);post('render-request',{state:clone(doc)});};
window.addEventListener('message',async ev=>{
  if(ev.source!==parent||ev.origin!==location.origin)return;const d=ev.data;if(!d||d.nodeId!==nodeId)return;
  if(d.type==='c3d:init'){if(!initialized){initialized=true;await restore(d.state);wireAssets(d.content);if(d.videoPath)showVideo(d.videoPath);}else wireAssets(d.content);}
  else if(d.type==='c3d:select')setSelected(d.selected);
  else if(d.type==='c3d:set-state'){await restore(d.state);past.length=0;future.length=0;refreshUI();}
  else if(d.type==='c3d:content')wireAssets(d.content);
  else if(d.type==='c3d:uploaded'){const job=uploads.get(d.requestId);if(job){clearTimeout(job.timeout);uploads.delete(d.requestId);d.error?job.reject(Error(d.error)):job.resolve(d.path);}}
  else if(d.type==='c3d:rendered'){rendering=false;$('renderButton').disabled=false;if(d.error){$('renderStatus').textContent='Render failed';notice(d.error);}else {showVideo(d.path);if(renderSnapshot!==JSON.stringify(doc))$('renderStatus').textContent='Draft saved from the earlier scene. Render again to include your latest edits.';}}
});
function showVideo(path){const url=urlFor(path),video=$('renderVideo');video.src=url+(url.includes('?')?'&':'?')+'v='+Date.now();video.hidden=false;$('renderEmpty').hidden=true;$('download').href=video.src;$('download').hidden=false;$('renderStatus').textContent='MP4 ready. Connect this node to Video generation.';$('saveStatus').textContent='Render saved';}
function tick(now){if(renderOnly)return;if(!lastTick)lastTick=now;if(playing){time+=Math.min(.1,(now-lastTick)/1000);if(time>=doc.duration){time=doc.duration;playing=false;$('play').textContent='Play';}}lastTick=now;orbit.update();if(!gizmo.dragging){const elapsed=time;seek(playing?Math.floor(time*doc.fps)/doc.fps:time);time=elapsed;}else renderer.render(scene,editCamera);requestAnimationFrame(tick);}
window.__composer3d={load:restore,seek,document:()=>clone(doc),ready:()=>pending,errors:()=>[...loadingErrors.values()],render:async t=>{await pending;if(loadingErrors.size)throw Error([...loadingErrors.values()].join('; '));shotView=true;resize();seek(t);return renderer.domElement.toDataURL('image/png');}};
setSelected(!nodeId || parent===window);refreshUI();resize();if(!renderOnly)requestAnimationFrame(tick);post('ready');
