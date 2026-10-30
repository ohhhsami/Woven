/* Host-side persistence for the driven 3D composer. */
window.WovenComposer3D = {
  async handle(d, ctx) {
    if (!['c3d:upload', 'c3d:render-request'].includes(d.type)) return;
    const {canonicalPath, bakedPath, apiUrl, post, onChange, onOutput} = ctx;
    const request = async (endpoint, body) => {
      const response = await fetch(apiUrl(endpoint), {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      const result = await response.json();
      if (!response.ok || result.error) throw new Error(result.error || 'Request failed');
      return result;
    };
    if (d.type === 'c3d:upload') {
      try {
        const name=String(d.name||'asset').replace(/[^a-zA-Z0-9._-]/g,'_');
        if (!/\.(glb|png|jpe?g|webp|svg)$/i.test(name)) throw new Error('Import a GLB, glTF bundle, or image.');
        const path=canonicalPath.replace(/\.json$/, '-assets/')+crypto.randomUUID()+'-'+name;
        await request('/__write_binary',{path,dataUrl:d.dataUrl});
        post({type:'c3d:uploaded',requestId:d.requestId,path});
      } catch(error) { post({type:'c3d:uploaded',requestId:d.requestId,error:error.message}); }
      return;
    }
    try {
      onChange({runStatus:'running',runError:''});
      // The renderer receives an immutable snapshot. A later edit cannot alter this job.
      await request('/__write_text',{path:canonicalPath,text:JSON.stringify(d.state)});
      const result=await request('/__render_3d',{document:d.state,output:bakedPath});
      onChange({bakedPath:result.path,bakedAt:new Date().toISOString(),runStatus:'done',runError:''});
      onOutput?.(result.path);
      window.dispatchEvent(new CustomEvent('th:asset-refresh',{detail:{paths:[result.path]}}));
      post({type:'c3d:rendered',path:result.path});
    } catch(error) {
      onChange({runStatus:'error',runError:error.message});
      post({type:'c3d:rendered',error:error.message});
    }
  }
};
