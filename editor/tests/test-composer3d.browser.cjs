/* Real node host, file persistence, GPU preview, frame rendering and MP4 validation. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {spawn,execFileSync}=require('node:child_process');
const {chromium}=require('../tools/node_modules/playwright');
const root=path.resolve(__dirname,'../..'),output=process.env.WOVEN_C3D_QA_OUTPUT||path.join(__dirname,'.composer3d-output');
async function main(){
  fs.mkdirSync(output,{recursive:true});
  const server=spawn('python3',[path.join(__dirname,'composer3d_fixture.py')]);let browser;
  server.stderr.on('data',b=>process.stderr.write(b));
  try{
    const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(String(b).trim())));server.once('error',reject);});
    const base='http://127.0.0.1:'+port;
    browser=await chromium.launch({headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
    const page=await browser.newPage({viewport:{width:1920,height:1200}}),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(base+'/fixture');
    for(const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js','https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js','https://unpkg.com/htm@3.1.1/dist/htm.umd.js'])await page.addScriptTag({url});
    await page.addStyleTag({path:path.join(root,'editor/styles.css')});
    // Accommodate installations with the optional editor interaction layer.
    await page.addStyleTag({path:path.join(root,'editor/tools/_shared/node-controls.css')});
    await page.addScriptTag({path:path.join(root,'editor/tools/_shared/node-controls.js')});
    const interaction=path.join(root,'editor/tools/_shared/interaction.js');
    if(fs.existsSync(interaction))await page.addScriptTag({path:interaction});
    for(const name of ['tools/composer3d/bridge.js','prompts/media-models.js','context-policy.js','kinds/logic_nodes.js'])await page.addScriptTag({path:path.join(root,'editor',name)});
    await page.evaluate(async()=>{window.__thKindRegistry=await (await fetch('/__kinds/registry')).json();});
    await page.evaluate(()=>{window.EDITOR_DATA={meta:{project:'Fixture',prototype:'demo'},frames:[],entities:[],tokens:[],primitives:[]};});
    let app=fs.readFileSync(path.join(root,'editor/app.js'),'utf8');
    app=app.replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);','window.fixtureRoot=createRoot(document.getElementById("root"));');
    const runStart=app.indexOf('  const runSkill = useCallback(')+'  const runSkill = useCallback('.length;
    const runEnd=app.indexOf('  }, [data, setData]);',runStart);
    const runner=app.slice(runStart,runEnd)+'  }';
    app+=`window.runDraftFixture=async initial=>{let data=initial,states={};const setData=fn=>{data=fn(data)},setRunStates=fn=>{states=fn(states)};const runSkill=${runner};await runSkill('gen');return {data,states};};`;
    app+=`
      activeProjectId=()=>"fixture";activePrototypeSlug=()=>"demo";
      window.testResolve=resolveUpstreamInputs;
      function Fixture(){const[nodes,setNodes]=useState([{id:'shot',kind:'composer-3d',x:380,y:160,w:760,h:600}]);const[edges,setEdges]=useState([]);const[zoom,setZoom]=useState(1),[active,setActive]=useState(true);
        window.fixture={nodes,setNodes,edges,setEdges,setZoom,setActive};
        return html\`<div style=\${{transform:"scale("+zoom+")",transformOrigin:"0 0"}}>\${nodes.filter(n=>n.kind==='composer-3d'||n.kind==='spline-3d'||n.kind==='skill').map(n=>{
          const Component=n.kind==='spline-3d'?WorkflowSpline3DNode:n.kind==='skill'?WorkflowSkillNode:WorkflowDrivenToolNode;
          return html\`<\${Component} key=\${n.id} node=\${n} allNodes=\${nodes} allEdges=\${edges} zoom=\${zoom} selected=\${active} lodVisible=\${true}
          onChange=\${patch=>setNodes(ns=>ns.map(item=>item.id===n.id?{...item,...patch}:item))}
          onBakeAutoCreateOutput=\${p=>spawnAppNodeOutput(updater=>setNodes(ns=>updater({nodes:ns,edges}).nodes),n,p)}
          onSelect=\${()=>setActive(true)} onDeselect=\${()=>setActive(false)} onMove=\${()=>{}} onResize=\${()=>{}} onRemove=\${()=>{}} onStartEdge=\${()=>{}}/>\`;
        })}</div>\`;}
      fixtureRoot.render(html\`<\${Fixture}/>\`);
    `;
    await page.addScriptTag({content:app});
    const iframe=page.frameLocator('iframe[title="3D composer"]');
    await iframe.locator('body.detached-panels').waitFor();
    for(const theme of ['light','dark'])for(const zoom of [.7,1,1.4]){
      await page.evaluate(({theme,zoom})=>{document.documentElement.dataset.theme=theme;fixture.setZoom(zoom);},{theme,zoom});
      await iframe.locator('body').evaluate((body,theme)=>{body.ownerDocument.documentElement.dataset.theme=theme;},theme);
      await page.waitForTimeout(250);
      const node=await page.locator('[data-node-id="shot"]').boundingBox(),frame=await page.locator('iframe[title="3D composer"]').boundingBox();
      const layout=await iframe.locator('body').evaluate(()=>{const rect=id=>{const r=document.getElementById(id).getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height};};return {left:rect('objectsPanel'),right:rect('inspector'),core:rect('coreCanvas'),toolbar:rect('topbar'),viewport:innerWidth};});
      assert.ok(Math.abs(frame.width/layout.viewport-zoom)<.02,'chrome scales with the node at '+zoom);
      assert.ok(frame.x+layout.left.right*zoom<=node.x-6*zoom,'objects panel stays outside the node');
      assert.ok(frame.x+layout.right.left*zoom>=node.x+node.width+6*zoom,'inspector stays outside the node');
      assert.ok(Math.abs(frame.x+layout.core.left*zoom-node.x)<2,'core left aligns with node');
      assert.ok(Math.abs(frame.y+layout.core.top*zoom-node.y-30*zoom)<2,'core top clears node header');
      assert.ok(frame.y+layout.toolbar.bottom*zoom<=node.y-6*zoom,'toolbar clears node header');
      assert.equal(Math.round(layout.left.width),240);assert.equal(Math.round(layout.right.width),280);
      assert.ok(Math.abs(layout.toolbar.left-layout.core.left)<1,'toolbar starts at the middle node');
      assert.ok(Math.abs(layout.toolbar.right-layout.core.right)<1,'toolbar ends at the middle node');
      await page.screenshot({path:path.join(output,'panels-'+theme+'-'+zoom+'.png')});
    }
    await page.evaluate(()=>{fixture.setZoom(1);fixture.setActive(false);});
    await iframe.locator('#objectsPanel').waitFor({state:'hidden'});await iframe.locator('#inspector').waitFor({state:'hidden'});await iframe.locator('#topbar').waitFor({state:'hidden'});
    await page.evaluate(()=>fixture.setActive(true));await iframe.locator('#objectsPanel').waitFor();
    await iframe.locator('[data-tab="render"]').click();await iframe.locator('#objectsPanel').waitFor({state:'hidden'});
    await iframe.locator('[data-tab="scene"]').click();await iframe.locator('#objectsPanel').waitFor();
    const renderPage=await browser.newPage({viewport:{width:640,height:360}});
    await renderPage.goto(base+'/editor/tools/composer3d/index.html?render=1');await renderPage.waitForFunction(()=>window.__composer3d);
    assert.equal(await renderPage.locator('[data-float-panel]:visible').count(),0,'headless render has no editor panels');
    const viewport=await renderPage.locator('#viewport').boundingBox();assert.equal(viewport.width,640);assert.equal(viewport.height,360);await renderPage.close();
    if(process.env.WOVEN_C3D_LAYOUT_ONLY){assert.deepEqual(errors,[]);console.log('PASS: 3D Composer outside-node panels, header clearance, 70/100/140 zoom, both themes, deselection, tabs and render-only viewport');return;}
    await iframe.locator('#addBox').click();
    await iframe.locator('#addKey').click();
    const frame=page.frames().find(f=>f.url().includes('/composer3d/index.html'));
    await frame.evaluate(()=>{const e=document.getElementById('scrub');e.value=3;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'));});
    await iframe.getByLabel('Position X',{exact:true}).fill('2');await iframe.getByLabel('Position X',{exact:true}).press('Tab');
    await iframe.locator('#duration').fill('3');await iframe.locator('#duration').press('Tab');
    assert.equal((await frame.evaluate(()=>window.__composer3d.document())).objects[0].keys.length,2);
    await iframe.locator('#undo').click();assert.equal((await frame.evaluate(()=>window.__composer3d.document())).duration,5);
    await iframe.locator('#redo').click();assert.equal((await frame.evaluate(()=>window.__composer3d.document())).duration,3);
    // A flat image is persisted as a project file and remains after state reload.
    await iframe.locator('#files').setInputFiles({name:'cutout.svg',mimeType:'image/svg+xml',buffer:Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><circle cx="50" cy="50" r="45" fill="#ff8259"/></svg>')});
    await page.waitForFunction(()=>fixture.nodes[0].doc?.objects.length===2);
    assert.match((await frame.evaluate(()=>window.__composer3d.document())).objects[1].src,/^source\/demo\//);
    const saved=await frame.evaluate(()=>window.__composer3d.document());
    await frame.evaluate(d=>window.__composer3d.load(d),saved);
    assert.equal((await frame.evaluate(()=>window.__composer3d.errors())).length,0);
    await iframe.locator('[data-tab="timeline"]').click();await iframe.locator('#start').click();await iframe.locator('#play').click();
    await page.waitForTimeout(350);assert.ok(Number(await iframe.locator('#scrub').inputValue())>0,'playback advances');await iframe.locator('#play').click();
    // Publish a rigged model from the real 3D editor host and wire it to the composer.
    await page.evaluate(()=>fixture.setNodes(ns=>[...ns,{id:'native',kind:'spline-3d',x:1120,y:20,w:720,h:540,scene:{v:1,objects:[{name:'body',kind:'box',pos:[0,.6,0],rot:[0,0,0],scl:[1,1,1],color:'#ff8259'}],rig:{joints:[{name:'root',parent:null,pos:[0,.6,0]}],bind:{body:'root'}},anim:{duration:3,loop:true,tracks:[{joint:'root',type:'rotation',times:[0,1.5,3],values:[[0,0,0],[0,1.5,0],[0,3,0]]}]}}}]));
    await page.waitForFunction(()=>fixture.nodes.find(n=>n.id==='native')?.modelPath,{timeout:90000});
    await page.evaluate(()=>fixture.setEdges([{from:'native.out',to:'shot.in'}]));
    await iframe.locator('[data-tab="scene"]').click();
    await iframe.locator('#assets button').click();
    await page.waitForFunction(()=>fixture.nodes[0].doc?.objects.length===3);
    await frame.evaluate(()=>window.__composer3d.ready());
    assert.equal((await frame.evaluate(()=>window.__composer3d.errors())).length,0);
    assert.ok(await iframe.locator('#selectionFields select').count(),'published animation clip is available');
    const first=await frame.evaluate(()=>window.__composer3d.render(0));
    const middle=await frame.evaluate(()=>window.__composer3d.render(1.5));
    assert.notEqual(first,middle,'timeline changes the rendered camera frame');
    await page.screenshot({path:path.join(output,'scene-wired.png')});
    const modelPath=await page.evaluate(()=>fixture.nodes.find(n=>n.id==='native').modelPath);
    await iframe.locator('#files').setInputFiles(path.join(output,'project',modelPath));
    await page.waitForFunction(()=>fixture.nodes[0].doc?.objects.length===4);
    await frame.evaluate(()=>window.__composer3d.ready());
    assert.equal((await frame.evaluate(()=>window.__composer3d.errors())).length,0,'GLB file import succeeds');
    await iframe.locator('[data-tab="render"]').click();
    await iframe.locator('#renderButton').click();
    await page.waitForFunction(()=>fixture.nodes[0].bakedPath,{timeout:300000});
    const nodes=await page.evaluate(()=>fixture.nodes);assert.equal(nodes[0].runStatus,'done');assert.ok(nodes.some(n=>n.assetKind==='video'));
    const file=path.join(output,'project',nodes[0].bakedPath);assert.ok(fs.statSync(file).size>1000);
    const probe=JSON.parse(execFileSync('ffprobe',['-v','error','-show_streams','-show_format','-of','json',file],{encoding:'utf8'}));
    assert.equal(probe.streams[0].width,1280);assert.equal(probe.streams[0].height,720);assert.equal(+probe.streams[0].nb_frames,72);assert.equal(+probe.format.duration,3);
    await iframe.locator('#renderVideo').evaluate(video=>video.play());await page.waitForTimeout(250);assert.ok(await iframe.locator('#renderVideo').evaluate(v=>v.currentTime>0));
    await page.screenshot({path:path.join(output,'render.png')});
    // Input resolution must retain raw models and the producer snapshot path.
    const wired=await page.evaluate(()=>testResolve({id:'target',kind:'composer-3d'},[{id:'native',kind:'spline-3d',bakedPath:'source/demo/a.scene.json',modelPath:'source/demo/a.glb'}],[{from:'native.out',to:'target.in'}]));
    assert.equal(wired[0].type,'asset');
    await page.evaluate(()=>{fixture.setNodes(ns=>[...ns,{id:'video',kind:'skill',skill:'video-gen',model:'fal-ai/veo3.1',x:1120,y:600,w:280,h:280}]);fixture.setEdges(es=>[...es,{from:'shot.out',to:'video.in'}]);});
    await page.waitForSelector('[data-node-id="video"] select.workflow-node-skill-modelpick');
    assert.equal(await page.locator('[data-node-id="video"] select.workflow-node-skill-modelpick').inputValue(),'fal-ai/kling-video/o3/pro/video-to-video/edit');
    let generation;
    await page.route('**/__asset_generate?*',route=>{generation=route.request().postDataJSON();return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({ok:true,path:generation.output})});});
    const dispatch=await page.evaluate(()=>runDraftFixture({nodes:[
      {id:'draft',kind:'composer-3d',bakedPath:'source/demo/video/composer3d-shot.mp4'},
      {id:'prompt',kind:'prompt',text:'Turn this draft into a cinematic shot'},
      {id:'gen',kind:'skill',skill:'video-gen',model:'fal-ai/veo3.1'},
      {id:'result',kind:'asset',assetKind:'video',path:'source/demo/video/finished.mp4'}],
      edges:[{from:'draft.out',to:'gen.in'},{from:'prompt.out',to:'gen.in'},{from:'gen.out',to:'result.in'}]}));
    assert.equal(dispatch.states.gen.status,'done',JSON.stringify(dispatch.states));
    assert.equal(generation.input_path,'source/demo/video/composer3d-shot.mp4');
    assert.equal(generation.model,'fal-ai/kling-video/o3/pro/video-to-video/edit');
    assert.equal(generation.provider,'fal');
    assert.deepEqual(errors,[]);
    console.log('PASS: host persistence, cutout import, keyframes, undo/redo, playback, real 72-frame MP4, output asset, native rigged model wiring and video model selection');
  }finally{if(browser)await browser.close();server.kill('SIGTERM');}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
