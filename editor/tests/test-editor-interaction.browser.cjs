/* Real editor fixtures with in-memory files. No running daemon or project writes. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.resolve(__dirname, '../..');
const output = process.env.WOVEN_QA_OUTPUT || path.join(__dirname, '.interaction-output');
fs.mkdirSync(output, { recursive: true });
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://fixture');
  if (url.pathname === '/fixture') return res.end('<!doctype html><div id="root"></div>');
  if (url.pathname.startsWith('/__')) { res.setHeader('Content-Type', 'application/json'); return res.end('{}'); }
  if (url.pathname === '/shape.svg') { res.setHeader('Content-Type','image/svg+xml'); return res.end('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect width="200" height="100" fill="#126b68"/></svg>'); }
  const file = path.resolve(root, '.' + url.pathname);
  if (!file.startsWith(root + '/') || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; return res.end(); }
  const type = path.extname(file);
  res.setHeader('Content-Type', ({'.js':'text/javascript','.css':'text/css','.html':'text/html','.svg':'image/svg+xml'})[type] || 'application/octet-stream');
  let content = fs.readFileSync(file);
  if (file.endsWith('/hyperframes/index.html')) content = content.toString().replace('    var params = new URLSearchParams', '    window.motionTest = { doc: () => doc, key: () => selectedKeyId, selected: () => selectedId, bake: () => bakeHtml(), history: () => localHistory.size };\n    var params = new URLSearchParams');
  if (file.endsWith('/fonteditor/index.html')) content = content.toString().replace('})();', 'window.fontTest = code => eval(code);\n})();');
  if (file.endsWith('/mmcomposer/index.html')) content = content.toString().replace('\n</script>\n</body>', '\nwindow.mmTest = code => eval(code);\n</script>\n</body>');
  res.end(content);
});
async function drag(page, from, to, cancel) {
  await page.mouse.move(from.x, from.y); await page.mouse.down();
  await page.mouse.move(to.x, to.y, { steps: 5 });
  if (cancel) await page.keyboard.press('Escape');
  await page.mouse.up();
}
async function boxPoint(locator, fx = .5, fy = .5) {
  const b = await locator.boundingBox(); assert.ok(b, 'target has bounds');
  return { x: b.x + b.width * fx, y: b.y + b.height * fy };
}
async function native(page, base) {
  await page.goto(base + '/fixture');
  for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js','https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js','https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
  await page.addStyleTag({ path: path.join(root, 'editor/styles.css') });
  await page.addStyleTag({ path: path.join(root, 'editor/tools/_shared/node-controls.css') });
  for (const name of ['tools/_shared/node-controls.js','tools/_shared/interaction.js','edit-engine.js','edit-components.js','edit-controls.js','context-policy.js','kinds/logic_nodes.js']) await page.addScriptTag({ path: path.join(root, 'editor', name) });
  await page.evaluate(() => { window.EDITOR_DATA = {meta:{project:'Fixture',prototype:'demo'},frames:[],entities:[],tokens:[],primitives:[]}; });
  let app = fs.readFileSync(path.join(root,'editor/app.js'),'utf8');
  app = app.replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', 'window.fixtureRoot = createRoot(document.getElementById("root"));');
  app += `
  window.bakeVector = _vecSerializeSvg;
  function InteractionFixture() {
    const [nodes,setNodes] = useState([
      {id:'vector',kind:'vector-editor',x:280,y:160,w:720,h:520,canvasW:800,canvasH:600,selection:['path'],shapes:[{id:'path',type:'path',name:'Curve',fill:'none',stroke:'#126b68',strokeWidth:5,d:'M 100 100 C 160 100 260 200 300 200 L 400 300',anchors:{subpaths:[{closed:false,anchors:[{x:100,y:100,outX:160,outY:100,radius:9,mirror:false,note:'retain'},{x:300,y:200,inX:260,inY:200},{x:400,y:300}]}]}}],groups:[]},
      {id:'second',kind:'vector-editor',x:1100,y:800,w:600,h:400,canvasW:800,canvasH:600,shapes:[],groups:[],selection:[]},
      {id:'composer',kind:'composer',x:280,y:800,w:650,h:420,canvasW:800,canvasH:600,layers:[{assetId:'asset',visible:true,opacity:1,anchor:'top-left',offsetX:100,offsetY:100,width:200,height:100}]},
      {id:'asset',kind:'asset',assetKind:'image',path:'shape.svg',name:'Sample'}
    ]);
    const [edges,setEdges] = useState([{id:'wire',from:'asset.out',to:'composer.in'}]);
    const [selected,setSelected] = useState('vector');
    const [scale,setScale] = useState(1);
    window.fixture = {nodes,edges,setNodes,setScale,historyOwner:()=>WovenInteraction.owner};
    useEffect(()=>{ const handler=e=>{ if(wfOwnsInput({current:'main'}) && e.key==='Delete') window.outerDeletes=(window.outerDeletes||0)+1; };
      window.addEventListener('keydown',handler); return ()=>window.removeEventListener('keydown',handler); },[]);
    return html\`<div data-input-surface="main" onPointerDownCapture=\${e=>wfClaimSurface('main',e)} style=\${{position:'relative',width:'2000px',height:'1400px',transform:'scale('+scale+')',transformOrigin:'0 0'}}>
      \${nodes.filter(n=>n.kind!=='asset').map(n=>{const Component=n.kind==='composer'?WorkflowComposerNode:WorkflowVectorEditorNode;return html\`<\${Component} key=\${n.id} node=\${n} zoom=\${scale} selected=\${selected===n.id} onSelect=\${()=>setSelected(n.id)}
        onChange=\${patch=>setNodes(ns=>ns.map(x=>x.id===n.id?{...x,...patch}:x))} allNodes=\${nodes} allEdges=\${edges}
        onMove=\${()=>{}} onResize=\${()=>{}} onRemove=\${()=>{}} onStartEdge=\${()=>{}} onBakeAutoCreateOutput=\${()=>{}}
        onUnwireAsset=\${id=>setEdges(es=>es.filter(e=>e.from!==id+'.out'))} onRestoreEdges=\${setEdges}/>\`;})}
    </div>\`;
  }
  function DrivenFixture({kind}) {
    const [scale,setScale]=useState(1),[node,setNode]=useState({id:'driven',kind,x:420,y:180,w:700,h:520});
    const change=useCallback(p=>setNode(n=>({...n,...p})),[]);
    const report=useCallback((id,layout)=>{window.drivenLayout=layout;},[]);
    const empty=useMemo(()=>[],[]), noop=useCallback(()=>{},[]);
    window.drivenScale=setScale;
    return React.createElement('div',{style:{position:'relative',transform:'scale('+scale+')',transformOrigin:'0 0'}},React.createElement(WorkflowDrivenToolNode,{node,zoom:scale,selected:true,onSelect:noop,onDeselect:noop,onChange:change,onMove:noop,onResize:noop,onRemove:noop,onStartEdge:noop,allNodes:empty,allEdges:empty,reportAppNodeLayout:report,lodVisible:true}));
  }
  window.mountDriven=kind=>fixtureRoot.render(React.createElement(DrivenFixture,{kind,key:kind}));
  fixtureRoot.render(html\`<\${InteractionFixture}/>\`);
  `;
  await page.addScriptTag({ content: app });
  await page.locator('[data-node-id="vector"] .workflow-vector-stage').waitFor();
  const v = page.locator('[data-node-id="vector"]');
  await v.locator('[data-shape-id="path"]').first().click({ position: { x: 4, y: 4 }, force: true });
  // Claim through a real floating control, then enter points with Enter.
  await v.locator('.workflow-vector-layer-row').first().click().catch(async () => { await v.locator('.workflow-vector-stage').click({position:{x:80,y:80}}); });
  await page.evaluate(() => { const el=document.querySelector('[data-node-id="vector"]'); WovenInteraction.claim({surface:'main',nodeId:'vector',element:el}); fixture.setNodes(ns=>ns.map(n=>n.id==='vector'?{...n,selection:['path']}:n)); });
  await page.keyboard.press('Enter');
  const anchor = v.locator('.workflow-vector-nodeedit rect').first(); await anchor.waitFor();
  await anchor.click();
  const original = await page.evaluate(() => fixture.nodes[0].shapes[0].anchors.subpaths[0].anchors[0]);
  await page.keyboard.press('ArrowRight');
  let moved = await page.evaluate(() => fixture.nodes[0].shapes[0].anchors.subpaths[0].anchors[0]);
  assert.equal(moved.x, original.x + 1); assert.equal(moved.radius, 9); assert.equal(moved.mirror, false); assert.equal(moved.note, 'retain');
  await page.keyboard.press('Control+z');
  assert.equal(await page.evaluate(() => fixture.nodes[0].shapes[0].anchors.subpaths[0].anchors[0].x), original.x);
  // A single click in Add point mode and a double-click each insert once.
  const countPoints=()=>page.evaluate(()=>fixture.nodes[0].shapes[0].anchors.subpaths[0].anchors.length);
  const segmentMid=()=>v.locator('.wn-segment-hit').first().evaluate(el=>{const p=el.getPointAtLength(el.getTotalLength()/2);const q=new DOMPoint(p.x,p.y).matrixTransform(el.getScreenCTM());return {x:q.x,y:q.y};});
  const countBefore=await countPoints();
  await v.getByRole('button',{name:'Add point',exact:true}).click();
  let midpoint=await segmentMid();await page.mouse.click(midpoint.x,midpoint.y);
  assert.equal(await countPoints(),countBefore+1,'Add point single click inserts one anchor');
  await page.keyboard.press('Control+z');assert.equal(await countPoints(),countBefore);
  midpoint=await segmentMid();await page.mouse.dblclick(midpoint.x,midpoint.y);
  assert.equal(await countPoints(),countBefore+1,'double click in Add point mode inserts only one anchor');
  await page.keyboard.press('Control+z');await v.getByRole('button',{name:'Select points',exact:true}).click();await anchor.click();
  for (const zoom of [.5, 1, 2]) {
    await page.evaluate(z => fixture.setScale(z), zoom); await page.waitForTimeout(80);
    const p = await boxPoint(anchor);
    const before = await page.evaluate(() => JSON.stringify(fixture.nodes[0].shapes));
    await drag(page,p,{x:p.x+24,y:p.y+12},true);
    assert.equal(await page.evaluate(() => JSON.stringify(fixture.nodes[0].shapes)), before, 'cancel at zoom '+zoom);
  }
  await page.evaluate(() => fixture.setScale(1)); await page.waitForTimeout(80);
  const p = await boxPoint(anchor); await drag(page,p,{x:p.x+30,y:p.y+15});
  moved = await page.evaluate(() => fixture.nodes[0].shapes[0].anchors.subpaths[0].anchors[0]);
  assert.ok(moved.x > original.x); assert.equal(moved.radius, 9); assert.equal(moved.mirror, false);
  await page.keyboard.press('Control+z');
  assert.equal(await page.evaluate(() => fixture.nodes[0].shapes[0].anchors.subpaths[0].anchors[0].x), original.x, 'one undo reverses full point drag');
  assert.match(await page.evaluate(() => bakeVector(fixture.nodes[0])), /<svg/);
  await page.keyboard.press('Escape'); await page.keyboard.press('Delete');
  assert.equal(await page.evaluate(() => fixture.nodes[0].shapes.length), 1, 'point mode with no point cannot delete path');
  assert.equal(await page.evaluate(() => window.outerDeletes || 0), 0);
  const c = page.locator('[data-node-id="composer"]');
  const item = c.locator('[data-layer-idx="0"]'); await item.waitFor();
  const cp = await boxPoint(item); await drag(page,cp,{x:cp.x+25,y:cp.y+15});
  assert.ok(await page.evaluate(() => fixture.nodes.find(n=>n.id==='composer').layers[0].offsetX > 100), 'first drag selects and moves');
  await page.keyboard.press('Control+z');
  assert.equal(await page.evaluate(() => fixture.nodes.find(n=>n.id==='composer').layers[0].offsetX),100);
  await page.keyboard.press('Delete');
  assert.equal(await page.evaluate(() => fixture.edges.length),0,'deleting last layer disconnects input');
  await page.keyboard.press('Control+z');
  assert.equal(await page.evaluate(() => fixture.edges.length),1,'undo restores input edge');
  assert.equal(await page.evaluate(() => fixture.nodes.find(n=>n.id==='composer').layers.length),1);
  const width = c.locator('.workflow-composer-right input[type="number"]').last();
  if (await width.count()) {
    const before = await page.evaluate(() => JSON.stringify(fixture.nodes.find(n=>n.id==='composer')));
    await width.fill('250'); await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(() => JSON.stringify(fixture.nodes.find(n=>n.id==='composer'))), before, 'Escape cancels property entry');
  }
  const owner = await page.evaluate(() => WovenInteraction.owner.nodeId);
  await v.locator('.workflow-vector-stage').hover();
  assert.equal(await page.evaluate(() => WovenInteraction.owner.nodeId),owner,'hover never claims ownership');
  await page.evaluate(() => {
    const second=document.querySelector('[data-node-id="second"]');
    second.setAttribute('data-input-surface','scratchpad');
    second.addEventListener('pointerdown',e=>wfClaimSurface('scratchpad',e),true);
  });
  await page.locator('[data-node-id="second"] .workflow-vector-stage').click();
  await page.keyboard.press('Delete');
  assert.equal(await page.evaluate(() => WovenInteraction.owner.surface),'scratchpad');
  assert.equal(await page.evaluate(() => window.outerDeletes || 0),0,'empty scratchpad editor Delete stays local');
  const second = page.locator('[data-node-id="second"] .workflow-vector-stage');
  const point = async (x,y) => second.evaluate((svg,p)=>{const v=svg.createSVGPoint();v.x=p.x;v.y=p.y;const q=v.matrixTransform(svg.getScreenCTM());return {x:q.x,y:q.y};},{x,y});
  await page.evaluate(()=>fixture.setNodes(ns=>ns.map(n=>n.id==='second'?{...n,activeTool:'pen'}:n)));
  await page.locator('[data-node-id="second"] [data-tool="pen"]').waitFor();
  let a=await point(100,100), b=await point(300,200), end=await point(400,300);
  await drag(page,a,{x:a.x+20,y:a.y}); await page.mouse.click(b.x,b.y); await page.mouse.click(end.x,end.y); await page.keyboard.press('Enter');
  assert.equal(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').shapes.length),1);
  assert.ok(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').shapes[0].anchors.subpaths[0].anchors[0].outX>100),'pen drag creates handles: '+JSON.stringify(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').shapes)));
  await page.keyboard.press('Control+z'); assert.equal(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').shapes.length),0);
  await page.keyboard.press('Control+Shift+z');
  await page.evaluate(()=>fixture.setNodes(ns=>ns.map(n=>n.id==='second'?{...n,activeTool:'pen'}:n)));
  await page.locator('[data-node-id="second"] [data-tool="pen"]').waitFor();
  await page.mouse.click(end.x,end.y); const next=await point(500,350); await page.mouse.click(next.x,next.y); await page.keyboard.press('Enter');
  assert.equal(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').shapes.length),1,'resume updates original path');
  assert.equal(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').shapes[0].anchors.subpaths[0].anchors.length),4);
  await page.keyboard.press('r'); await page.locator('[data-node-id="second"] [data-tool="rect"]').waitFor();
  const from=await point(550,400),to=await point(650,500);
  await drag(page,from,to); assert.equal(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').shapes.length),2,'rectangle drag creates shape');
  const rectStart=await point(600,450);
  const oldShapes=await page.evaluate(()=>JSON.stringify(fixture.nodes.find(n=>n.id==='second').shapes));
  await drag(page,rectStart,{x:rectStart.x+20,y:rectStart.y+12},true);
  assert.equal(await page.evaluate(()=>JSON.stringify(fixture.nodes.find(n=>n.id==='second').shapes)),oldShapes,'object drag cancels');
  await drag(page,rectStart,{x:rectStart.x+20,y:rectStart.y+12});
  assert.notEqual(await page.evaluate(()=>JSON.stringify(fixture.nodes.find(n=>n.id==='second').shapes)),oldShapes);
  await page.keyboard.press('Control+z');
  assert.equal(await page.evaluate(()=>JSON.stringify(fixture.nodes.find(n=>n.id==='second').shapes)),oldShapes,'object drag undoes once');
  // Presentation contract on the populated host editor.
  await page.evaluate(()=>fixture.setNodes(ns=>ns.map(n=>n.id==='second'?{...n,x:320,y:160}:n)));
  const pilot=page.locator('[data-node-id="second"]');
  await pilot.getByRole('button',{name:'Shapes',exact:true}).click();
  await page.getByRole('menuitemradio',{name:'Ellipse',exact:false}).click();
  assert.equal(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').activeTool),'ellipse');
  await pilot.getByRole('button',{name:'Select',exact:true}).click();
  await pilot.getByRole('button',{name:'Ellipse',exact:true}).click();
  assert.equal(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').activeTool),'ellipse','family remembers last tool');
  await pilot.getByRole('button',{name:'Shapes',exact:true}).click();
  const selectionBefore=await page.evaluate(()=>JSON.stringify(fixture.nodes.find(n=>n.id==='second').selection));
  await page.keyboard.press('Escape');
  assert.equal(await page.getByRole('menu').count(),0);
  assert.equal(await page.evaluate(()=>JSON.stringify(fixture.nodes.find(n=>n.id==='second').selection)),selectionBefore,'menu Escape preserves artwork selection');
  const trigger=pilot.getByRole('button',{name:'Ellipse',exact:true});const tb=await trigger.boundingBox();
  await page.mouse.move(tb.x+12,tb.y+12);await page.mouse.down();await page.waitForTimeout(380);
  await page.getByRole('menu').waitFor();await page.mouse.move(20,20);await page.mouse.up();
  assert.equal(await page.getByRole('menu').count(),0,'release outside cancels held menu');
  assert.equal(await page.evaluate(()=>fixture.nodes.find(n=>n.id==='second').activeTool),'ellipse','long press does not activate another tool');
  for(const theme of ['light','dark'])for(const z of [.7,1,1.4]){
    await page.evaluate(({theme,z})=>{document.documentElement.dataset.theme=theme;fixture.setScale(z);},{theme,z});await page.waitForTimeout(60);
    const box=await pilot.getByRole('button',{name:'Ellipse',exact:true}).boundingBox();assert.ok(Math.abs(box.width-32*z)<1,'tool cells scale with the node at '+z);
    await page.screenshot({path:path.join(output,'vector-controls-'+theme+'-'+z+'.png')});
  }
  await page.evaluate(()=>fixture.setScale(1));
  await page.screenshot({path:path.join(output,'native.png'),fullPage:true});
  for(const kind of ['image-editor','font-editor','hyperframes']){
    await page.evaluate(kind=>mountDriven(kind),kind);
    const iframe=page.frameLocator('.workflow-driven-frame');
    await iframe.locator('body.detached-panels').waitFor();
    for(const z of [.7,1,1.4]){
      await page.evaluate(z=>drivenScale(z),z);await page.waitForTimeout(150);
      const frame=await page.locator('.workflow-driven-frame').boundingBox();
      const local=await iframe.locator('body').evaluate(()=>({viewport:innerWidth,button:document.querySelector('[data-float-panel] .wn-button')?.getBoundingClientRect().width,core:document.getElementById('coreCanvas').getBoundingClientRect().width,toolbar:document.querySelector('[data-float-panel="top"]')?.getBoundingClientRect().width}));
      assert.ok(Math.abs(frame.width/local.viewport-z)<.02,'iframe chrome scales with the node '+kind+' '+z);
      assert.ok(Math.abs(local.core-700)<3,'internal artwork dimensions stay unchanged at '+z);
      assert.ok(Math.abs(local.toolbar-local.core)<2,'toolbar stays above the middle node for '+kind+' at '+z);
      await page.screenshot({path:path.join(output,kind+'-host-'+z+'.png')});
    }
  }
  console.log('PASS native: point modes, metadata, 50/100/200 zoom cancellation, local undo, no destructive fallback, composer first drag and bake');
}
async function motion(page, base) {
  await page.goto(base+'/editor/tools/hyperframes/index.html');
  await page.waitForFunction(() => window.motionTest && motionTest.doc());
  const segment = page.locator('.segment').first();
  await segment.click({position:{x:8,y:8}}); assert.equal(await page.evaluate(()=>motionTest.key()),null);
  const original = await page.evaluate(()=>JSON.stringify(motionTest.doc()));
  let p = await boxPoint(segment,.35);
  await drag(page,p,{x:p.x+40,y:p.y},true);
  assert.equal(await page.evaluate(()=>JSON.stringify(motionTest.doc())),original);
  p = await boxPoint(segment,.35); await drag(page,p,{x:p.x+40,y:p.y});
  assert.notEqual(await page.evaluate(()=>JSON.stringify(motionTest.doc())),original);
  await page.keyboard.press('Control+z'); assert.equal(await page.evaluate(()=>JSON.stringify(motionTest.doc())),original);
  await page.keyboard.press('Delete');
  assert.equal(await page.evaluate(()=>motionTest.doc().clips.length),JSON.parse(original).clips.length-1,'clip deletion targets clip');
  await page.keyboard.press('Control+z');
  assert.equal(await page.evaluate(()=>motionTest.doc().clips.length),JSON.parse(original).clips.length);
  const oldPlayback = await page.locator('#playBtn').innerText();
  const timelineBefore = await segment.evaluate(el=>el.style.left);
  await page.keyboard.down('Space'); p=await boxPoint(segment,.3); await drag(page,p,{x:p.x+25,y:p.y}); await page.keyboard.up('Space');
  assert.equal(await page.locator('#playBtn').innerText(),oldPlayback);
  assert.notEqual(await segment.evaluate(el=>el.style.left),timelineBefore,'Space drag navigates timeline');
  assert.match(await page.evaluate(()=>motionTest.bake()),/window\.__timelines/);
  await page.screenshot({path:path.join(output,'motion.png')});
  console.log('PASS Motion: explicit clip selection, cancellation, undo, clip deletion, Space drag and compatible bake');
}
async function image(page, base) {
  await page.goto(base+'/editor/tools/imageeditor/index.html');
  await page.waitForFunction(()=>typeof DOC !== 'undefined' && DOC.layers.length);
  await page.evaluate(()=>{ chooseTool('brush'); opt.color='#ff0000'; opt.size=30; });
  const target=page.locator('#viewCanvas'), p=await boxPoint(target);
  const before=await page.evaluate(()=>activeLayer().canvas.toDataURL());
  await drag(page,p,{x:p.x+40,y:p.y+15},true);
  assert.equal(await page.evaluate(()=>activeLayer().canvas.toDataURL()),before);
  await drag(page,p,{x:p.x+40,y:p.y+15});
  assert.notEqual(await page.evaluate(()=>activeLayer().canvas.toDataURL()),before);
  await page.keyboard.press('Control+z'); assert.equal(await page.evaluate(()=>activeLayer().canvas.toDataURL()),before);
  await page.keyboard.down('Alt'); assert.equal(await page.evaluate(()=>tool),'eyedrop');
  await target.click(); await page.keyboard.up('Alt'); assert.equal(await page.evaluate(()=>tool),'brush');
  await page.mouse.move(p.x,p.y); const width=await page.locator('#cursorRing').evaluate(el=>el.style.width);
  await page.keyboard.press(']'); assert.notEqual(await page.locator('#cursorRing').evaluate(el=>el.style.width),width);
  await page.evaluate(()=>chooseTool('lasso')); await drag(page,p,{x:p.x+30,y:p.y+30},true);
  assert.equal(await page.evaluate(()=>painting),false);
  assert.equal(await page.evaluate(()=>livePoints),null);
  await page.evaluate(()=>{document.body.classList.add('detached-panels');reportPanels();});
  await page.evaluate(()=>chooseTool('brush'));
  await page.keyboard.down('e');await page.waitForTimeout(330);await page.keyboard.up('e');
  assert.equal(await page.evaluate(()=>tool),'brush','held tool restores prior tool');
  await page.keyboard.press('e');assert.equal(await page.evaluate(()=>tool),'eraser','tap selects the tool');
  await page.getByRole('button',{name:'Choose Blur or Smudge',exact:true}).click();
  await page.getByRole('menuitemradio',{name:'Smudge',exact:false}).click();
  assert.equal(await page.evaluate(()=>tool),'smudge');
  await page.getByRole('button',{name:'Adjustments',exact:true}).click();
  assert.equal(await page.getByRole('menuitem').count(),4);
  await page.keyboard.press('Escape');assert.equal(await page.getByRole('menu').count(),0);
  await page.screenshot({path:path.join(output,'image.png')});
  console.log('PASS image: stroke cancel/undo, temporary eyedropper, immediate brush cursor and lasso cancellation');
}
async function font(page, base) {
  await page.goto(base+'/editor/tools/fonteditor/index.html');
  await page.waitForFunction(()=>window.fontTest && fontTest("!suppressEmit"));
  const run = code => page.evaluate(code => fontTest(code), code);
  await page.evaluate(()=>{document.body.classList.add('detached-panels');fontTest('reportPanels();drawCanvas()');});
  await run('Promise.all([renderGrid(),renderGrid(),renderGrid()])');
  assert.equal(await page.locator('#grid .cell').count(),await run('glyphList().length'),'stale glyph renders cannot append duplicate cells');
  const cellBox=await page.locator('#grid .cell').first().boundingBox();assert.ok(cellBox.height>=55 && cellBox.width>45,'glyph cells retain readable bounds');

  await run(`(()=>{
    current='A'; doc.glyphs.A={from:'custom',advanceWidth:600,path:'M 100 0 L 300 700 L 500 0 Z'};
    editState={data:doc.glyphs.A.path,advanceWidth:600,from:'custom',nodeEdit:true,selAnchor:null}; rebuildNodes();
    editState.anchors.subpaths[0].anchors[0].radius=12; editState.anchors.subpaths[0].anchors[0].hType='asymmetric';
    fontCommitted=fontSnapshot(); drawCanvas();
  })()`);
  const point=await run(`(()=>{ const cv=document.querySelector('#canvas'),r=cv.getBoundingClientRect();return {x:r.left+u2sx(100),y:r.top+u2sy(0)}; })()`);
  await page.mouse.click(point.x,point.y); await page.keyboard.press('ArrowUp');
  assert.equal(await run('editState.anchors.subpaths[0].anchors[0].y'),1);
  assert.equal(await run('editState.anchors.subpaths[0].anchors[0].radius'),12);
  await page.keyboard.press('Control+z'); assert.equal(await run('editState.anchors.subpaths[0].anchors[0].y'),0);
  await drag(page,point,{x:point.x+25,y:point.y-15},true);
  assert.equal(await run('editState.anchors.subpaths[0].anchors[0].y'),0);
  await drag(page,point,{x:point.x+25,y:point.y-15});
  assert.equal(await run('doc.glyphs.A.advanceWidth'),600);
  assert.equal(await run('normalizeDoc(doc).glyphs.A.anchors.subpaths[0].anchors[0].radius'),12);
  const exportResult=await run("compileAndBake().then(b=>({dataUrl:b?.dataUrl,width:b?.font.charToGlyph('A').advanceWidth}))");
  assert.equal(await run("compileAndBake().then(b=>{try{b.font.getPath('Handgloves 0123',8,70,42);return true}catch(e){return e.message}})"),true,'exported preview tolerates missing glyphs');
  assert.match(exportResult.dataUrl,/^data:font\/otf;base64,/); assert.equal(exportResult.width,600);
  assert.ok(await run("compileAndBake().then(b=>b.font.charToGlyph('A').path.getBoundingBox().y2>600)"),'export keeps the cap above its baseline');
  await page.evaluate(()=>{document.body.classList.add('detached-panels');fontTest('reportPanels();drawCanvas()');});
  const xField=page.locator('#anchorX');
  await run("editState.selAnchor='0:0';renderAnchorPanel();");
  const beforeField=await run('JSON.stringify(editState.anchors)');
  await xField.fill('333'); await page.keyboard.press('Escape');
  assert.equal(await run('JSON.stringify(editState.anchors)'),beforeField,'font property entry cancels');
  assert.equal(await xField.inputValue(),String(Math.round((await run('editState.anchors.subpaths[0].anchors[0].x'))*100)/100),'cancel restores displayed field');
  await page.screenshot({path:path.join(output,'font.png')});
  console.log('PASS font: Y-up nudge, metadata, local undo, cancellation, metrics and saved anchors');
}
async function multimedia(page, base) {
  await page.goto(base+'/editor/tools/mmcomposer/index.html');
  await page.waitForFunction(()=>window.mmTest);
  const run=code=>page.evaluate(code=>mmTest(code),code);
  await run("STATE.layers=[fillLayer({id:'local',name:'Shape'})];selId='local';committedMM=deep(STATE);rebuild();");
  await page.keyboard.press('ArrowRight');
  assert.ok(await run("STATE.layers[0].positioning.x > .5"));
  await page.keyboard.press('Control+z');
  assert.equal(await run("STATE.layers[0].positioning.x"),.5);
  await run("STATE.layers[0].positioning.mode='drawn';STATE.layers[0].positioning.paths=[];committedMM=deep(STATE);rebuild();");
  const p=await boxPoint(page.locator('#stageHost'));
  await drag(page,p,{x:p.x+40,y:p.y+25},true);
  assert.equal(await run("STATE.layers[0].positioning.paths.length"),0);
  await drag(page,p,{x:p.x+40,y:p.y+25});
  assert.equal(await run("STATE.layers[0].positioning.paths.length"),1);
  await page.keyboard.press('Control+z');
  assert.equal(await run("STATE.layers[0].positioning.paths.length"),0);
  await page.screenshot({path:path.join(output,'multimedia.png')});
  console.log('PASS multimedia: local nudge, undo, drawn path cancellation and one-step undo');
}

async function embedded(page, base) {
  await page.goto(base+'/fixture');
  await page.addScriptTag({path:path.join(root,'editor/tools/_shared/interaction.js')});
  const app=fs.readFileSync(path.join(root,'editor/app.js'),'utf8');
  await page.addScriptTag({content:app.slice(app.indexOf('let _wfActiveSurface ='),app.indexOf('// Per-node history contains document fields only.'))});
  await page.evaluate(base=>{
    window.released=[];window.addEventListener('message',e=>{if(e.data?.type?.endsWith(':deselect'))released.push(e.data);});
    const host=document.getElementById('root');
    host.innerHTML='<div data-input-surface="main"><div data-node-id="image-frame"><iframe id="image-frame" style="position:absolute;left:0;top:0;width:1050px;height:1000px;border:0" src="'+base+'/editor/tools/imageeditor/index.html?nodeId=image-frame"></iframe></div></div><div data-input-surface="scratchpad"><div data-node-id="font-frame"><iframe id="font-frame" style="position:absolute;left:1080px;top:0;width:800px;height:1000px;border:0" src="'+base+'/editor/tools/fonteditor/index.html?nodeId=font-frame"></iframe></div></div>';
  },base);
  const im=page.frameLocator('#image-frame'),ft=page.frameLocator('#font-frame');
  await im.locator('#viewCanvas').waitFor();await ft.locator('#canvas').waitFor();
  await page.waitForFunction(()=>document.querySelector('#image-frame').contentWindow.document.readyState==='complete' && document.querySelector('#font-frame').contentWindow.document.readyState==='complete');
  await page.evaluate(()=>{
    document.querySelector('#image-frame').contentWindow.postMessage({type:'image:select',nodeId:'image-frame',selected:true},'*');
    document.querySelector('#font-frame').contentWindow.postMessage({type:'font:select',nodeId:'font-frame',selected:true},'*');
  });
  await im.locator('#toolrail .tool').first().click();
  await page.waitForFunction(()=>WovenInteraction.owner.nodeId==='image-frame');
  assert.equal(await page.evaluate(()=>WovenInteraction.owner.zone),'properties');
  await ft.locator('#canvas').click();
  await page.waitForFunction(()=>WovenInteraction.owner.surface==='scratchpad');
  await im.locator('#toolrail .tool').first().hover();
  assert.equal(await page.evaluate(()=>WovenInteraction.owner.surface),'scratchpad','iframe hover never takes ownership');
  await im.locator('#toolrail .tool').first().click();
  await page.waitForFunction(()=>WovenInteraction.owner.nodeId==='image-frame');
  await page.evaluate(()=>document.querySelector('#image-frame').contentDocument.body.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerId:77})));
  await page.waitForFunction(()=>WovenInteraction.owner.nodeId===null && released.some(e=>e.type==='image:deselect'&&e.nodeId==='image-frame'));
  await page.screenshot({path:path.join(output,'embedded.png')});
  console.log('PASS embedded: floating tool ownership, two editors, scratchpad isolation, hover and backdrop release');
}

(async()=>{
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const base='http://127.0.0.1:'+server.address().port;
  const browser=await chromium.launch({headless:true});
  try {
    for(const [name,test] of Object.entries({native,motion,image,font,multimedia,embedded})) {
      if(process.argv[2] && process.argv[2]!==name) continue;
      const page=await browser.newPage({viewport:{width:1920,height:1400}}),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      try { await test(page,base); await page.evaluate(()=>{document.documentElement.dataset.theme='dark';window.dispatchEvent(new Event('resize'));}); await page.screenshot({path:path.join(output,name+'-dark.png')}); assert.deepEqual(errors,[],name+' browser errors'); }
      catch(e) { console.error(name,errors); await page.screenshot({path:path.join(output,name+'-failure.png')}); throw e; }
      finally { await page.close(); }
    }
  } finally { await browser.close(); server.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
