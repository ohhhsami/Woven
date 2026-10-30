/* Shared node chrome. Document engines retain ownership of edits and undo. */
(function (root) {
  'use strict';
  const paths = {
    select:'<path d="M5 3l13 9-7 1-3 7z"/>', points:'<path d="M5 3l13 9-7 1-3 7z"/><circle cx="18" cy="18" r="3"/>',
    plus:'<path d="M12 5v14M5 12h14"/>', minus:'<path d="M5 12h14"/>',
    more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    chevron:'<path d="M8 10l4 4 4-4"/>', eye:'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    hidden:'<path d="M3 3l18 18M10 5l2 0c6 0 10 7 10 7l-3 4M6 6c-3 2-4 6-4 6s4 7 10 7l4-1"/>',
    trash:'<path d="M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/>',
    layers:'<path d="M3 8l9-5 9 5-9 5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
    motion:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M10 9l6 3-6 3z"/>',
    play:'<path d="M8 4l12 8-12 8z"/>', pause:'<path d="M8 4v16M16 4v16"/>', restart:'<path d="M3 10a9 9 0 1 1 1 8M3 3v7h7"/>',
    key:'<path d="M12 3l9 9-9 9-9-9z"/>', component:'<path d="M12 3l9 9-9 9-9-9z"/>',
    corner:'<path d="M4 19l8-14 8 14"/><rect x="10" y="3" width="4" height="4"/>',
    mirrored:'<path d="M3 18C7 18 8 6 12 6s5 12 9 12M4 6h16"/><circle cx="4" cy="6" r="2"/><circle cx="20" cy="6" r="2"/>',
    independent:'<path d="M3 18C7 18 8 6 12 6s5 12 9 12M4 3l8 3 7 6"/><circle cx="4" cy="3" r="2"/><circle cx="19" cy="12" r="2"/>',
    rect:'<rect x="4" y="4" width="16" height="16" rx="1"/>', text:'<path d="M4 5h16M12 5v15M8 20h8"/>', asset:'<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="2"/><path d="M3 18l6-6 4 4 3-3 5 5"/>',
    union:'<path d="M3 3h11v7h7v11H10v-7H3z"/>', subtract:'<path d="M3 3h11v7h-4v4H3z"/><path stroke-dasharray="2 2" d="M10 10h11v11H10z"/>',
    intersect:'<path opacity=".4" d="M3 3h11v11H3zM10 10h11v11H10z"/><path d="M10 10h4v4h-4z"/>', exclude:'<path d="M3 3h11v7h7v11H10v-7H3zM10 10h4v4h-4z"/>',
    settings:'<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3"/><circle cx="15" cy="17" r="3"/>'
  };
  const icon = name => '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+(paths[name] || paths.more)+'</svg>';
  let open = null;
  const disclosureSelector='details.wn-selection-popover[open],details.wn-font-settings[open],details.wn-selection-menu[open]';
  root.addEventListener('keydown',e=>{if(open){open.key(e);return;}if(e.key==='Escape'){const details=[...document.querySelectorAll(disclosureSelector)].pop();if(details){e.preventDefault();e.stopImmediatePropagation();details.open=false;details.querySelector('summary')?.focus();}}},true);
  document.addEventListener('pointerdown',e=>{for(const details of document.querySelectorAll(disclosureSelector))if(!details.contains(e.target))details.open=false;},true);
  document.addEventListener('toggle',e=>{const details=e.target;if(details.open && details.matches?.(disclosureSelector))for(const other of document.querySelectorAll(disclosureSelector))if(other!==details)other.open=false;},true);
  function close(focus = false) { if (open) { const previous = open; open = null; previous.dispose(); if (focus && previous.trigger.isConnected) previous.trigger.focus(); } }
  function menu(trigger, items, options = {}) {
    if (open?.trigger === trigger) { close(true); return; }
    close();
    const doc = trigger.ownerDocument, win = doc.defaultView;
    const el = doc.createElement('div'); el.className = 'wn-menu'; el.setAttribute('role','menu');
    trigger.setAttribute('aria-expanded','true');
    const buttons = [];
    items.forEach(item => {
      if (item.separator) { const line=doc.createElement('div'); line.className='wn-menu-separator'; el.append(line); return; }
      const b=doc.createElement('button'); b.type='button'; b.setAttribute('role',item.checked != null ? 'menuitemradio' : 'menuitem');
      if(item.checked != null) b.setAttribute('aria-checked',String(item.checked));
      b.disabled=!!item.disabled; b.className='wn-menu-item'+(item.danger?' wn-danger':'');
      const mark=doc.createElement('span'); mark.className='wn-menu-icon'; mark.innerHTML=icon(item.icon || (item.checked ? 'key' : 'more')); b.append(mark);
      const label=doc.createElement('span'); label.textContent=item.label; b.append(label);
      const key=doc.createElement('kbd'); key.textContent=item.shortcut || ''; b.append(key);
      if(item.reason) b.title=item.reason;
      b.addEventListener('pointerdown',e=>e.stopPropagation());
      b.addEventListener('click',e=>{e.stopPropagation(); close(true); item.run?.();});
      el.append(b); buttons.push(b);
    });
    doc.body.append(el);
    const place=()=>{const r=trigger.getBoundingClientRect(); el.style.left=Math.max(8,Math.min(r.left,win.innerWidth-el.offsetWidth-8))+'px'; el.style.top=Math.max(8,r.bottom+el.offsetHeight+8>win.innerHeight?r.top-el.offsetHeight-4:r.bottom+4)+'px';}; place();
    const outside=e=>{if(!el.contains(e.target)&&!trigger.contains(e.target))close();};
    const key=e=>{if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();close(true);} else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault(); const enabled=buttons.filter(b=>!b.disabled), n=enabled.length; if(!n)return; let i=enabled.indexOf(doc.activeElement); i=e.key==='Home'?0:e.key==='End'?n-1:(i+(e.key==='ArrowUp'?-1:1)+n)%n; enabled[i].focus();} else if(e.key==='Tab'){close();} else if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopImmediatePropagation();doc.activeElement?.closest('.wn-menu-item')?.click();} else {e.stopImmediatePropagation();}};
    doc.addEventListener('pointerdown',outside,true); win.addEventListener('resize',place); win.addEventListener('blur',close);
    open={trigger,key,dispose(){el.remove(); trigger.setAttribute('aria-expanded','false');doc.removeEventListener('pointerdown',outside,true);win.removeEventListener('resize',place);win.removeEventListener('blur',close);}};
    if(!options.pointer) (buttons.find(b=>b.getAttribute('aria-checked')==='true'&&!b.disabled)||buttons.find(b=>!b.disabled))?.focus();
    return el;
  }
  function group(button, caret, getItems) {
    let timer=0, held=false, pointerId=null;
    const cancel=()=>{clearTimeout(timer);pointerId=null;};
    const show=()=>menu(caret,getItems(),{pointer:true});
    caret.onclick=e=>{e.stopPropagation();menu(caret,getItems());};
    button.addEventListener('contextmenu',e=>{e.preventDefault();show();});
    button.addEventListener('pointerdown',e=>{if(e.button!==0)return;held=false;pointerId=e.pointerId;timer=setTimeout(()=>{held=true;show();},350);});
    button.addEventListener('click',e=>{if(held){e.preventDefault();e.stopImmediatePropagation();held=false;}},true);
    const up=e=>{if(pointerId!==e.pointerId)return;cancel();if(held){const target=button.ownerDocument.elementFromPoint(e.clientX,e.clientY)?.closest('.wn-menu-item'); if(target&&!target.disabled)target.click();else close(true);}};
    button.ownerDocument.addEventListener('pointerup',up);
    button.addEventListener('pointercancel',cancel);
    return ()=>{cancel();button.ownerDocument.removeEventListener('pointerup',up);};
  }
  function action(label, name, run) {const b=document.createElement('button');b.type='button';b.className='wn-button';b.title=label;b.setAttribute('aria-label',label);b.innerHTML=icon(name);b.onclick=run;return b;}
  function outputs(prefix,nodeId,ids){
    if(root.parent===root)return;
    document.body.classList.add('wn-hosted-outputs');
    root.addEventListener('message',e=>{const d=e.data;if(e.source===root.parent && e.origin===location.origin && d?.nodeId===nodeId && d.type===prefix+':chrome-command' && ids.includes(d.action))document.getElementById(d.action)?.click();});
  }
  function observeTopBars(){
    const observer=new ResizeObserver(entries=>{
      if(entries.some(entry=>{const height=entry.target.offsetHeight;const changed=entry.target.__wnTopHeight!==height;entry.target.__wnTopHeight=height;return changed;}))root.dispatchEvent(new Event('resize'));
    });
    document.querySelectorAll('[data-float-panel="top"]').forEach(el=>observer.observe(el));
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',observeTopBars,{once:true});else observeTopBars();
  root.WovenNodeControls={icon,menu,close,group,action,outputs,chromeZoom:1};
  root.addEventListener('message',e=>{const d=e.data;const id=new URLSearchParams(location.search).get('nodeId');
    if(e.source!==root.parent || e.origin!==location.origin || d?.nodeId!==id || !['font:chrome-zoom','image:chrome-zoom','hyperframes:chrome-zoom','c3d:chrome-zoom'].includes(d.type))return;
    const z=Math.max(.1,Math.min(8,Number(d.zoom)||1));if(z===root.WovenNodeControls.chromeZoom)return;root.WovenNodeControls.chromeZoom=z;root.dispatchEvent(new Event('resize'));
  });
})(window);
