/* Render the same scene runtime at exact timeline timestamps, then encode H.264. */
const {chromium}=require('../node_modules/playwright');
const {spawn}=require('node:child_process');
const {once}=require('node:events');

async function render(options){
  const {document:doc,origin,projectId,output,ffmpeg}=options;
  let browser,encoder,stderr='';
  const children=[];
  const stop=()=>{for(const child of children)try{child.kill('SIGKILL');}catch(_){};};
  process.once('SIGTERM',()=>{stop();process.exit(1);});
  try{
    browser=await chromium.launch({headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
    const page=await browser.newPage({viewport:{width:doc.width,height:doc.height},deviceScaleFactor:1});
    const originURL=new URL(origin);
    await page.route('**/*',async route=>{
      const u=new URL(route.request().url());
      if(u.origin===originURL.origin){
        if(u.pathname.startsWith('/editor/'))return route.continue();
        if(u.pathname.startsWith('/source/')&&u.searchParams.get('project')===(projectId||null))return route.continue();
        return route.abort();
      }
      if(u.protocol==='https:'&&['esm.sh','cdn.jsdelivr.net'].includes(u.hostname))return route.continue();
      if(['data:','blob:'].includes(u.protocol))return route.continue();
      return route.abort();
    });
    const url=new URL('/editor/tools/composer3d/index.html',origin);url.searchParams.set('render','1');if(projectId)url.searchParams.set('project',projectId);
    await page.goto(url.href,{waitUntil:'networkidle',timeout:60000});
    await page.waitForFunction(()=>!!window.__composer3d,{timeout:60000});
    await page.evaluate(d=>window.__composer3d.load(d),doc);
    encoder=spawn(ffmpeg,['-hide_banner','-loglevel','error','-y','-f','image2pipe','-framerate',String(doc.fps),'-vcodec','png','-i','pipe:0','-an','-c:v','libx264','-preset','fast','-crf','19','-pix_fmt','yuv420p','-movflags','+faststart',output],{stdio:['pipe','ignore','pipe']});
    children.push(encoder);encoder.stderr.on('data',b=>{stderr=(stderr+b).slice(-4000);});
    const finished=new Promise((resolve,reject)=>{encoder.on('error',reject);encoder.on('exit',code=>code===0?resolve():reject(Error(stderr||'Video encoding failed')));});
    // Observe rejection immediately even while frame capture is in progress.
    finished.catch(()=>{});encoder.stdin.on('error',()=>{});
    for(let frame=0;frame<Math.round(doc.duration*doc.fps);frame++){
      const image=await page.evaluate(t=>window.__composer3d.render(t),frame/doc.fps);
      if(encoder.exitCode!==null)throw Error(stderr||'Video encoder stopped');
      if(!encoder.stdin.write(Buffer.from(image.split(',')[1],'base64')))await Promise.race([once(encoder.stdin,'drain'),finished]);
    }
    encoder.stdin.end();await finished;
  }finally{stop();if(browser)await browser.close();}
}
if(require.main===module){let input='';process.stdin.setEncoding('utf8');process.stdin.on('data',chunk=>input+=chunk);process.stdin.on('end',()=>render(JSON.parse(input)).catch(e=>{process.stderr.write(e.message+'\n');process.exitCode=1;}));}
module.exports={render};
