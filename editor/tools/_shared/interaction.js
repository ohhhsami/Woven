/* Shared local editor commands and cancellable gestures. No document format is owned here. */
(function (root) {
  'use strict';
  const clone = value => value == null || typeof value !== 'object' ? value :
    Array.isArray(value) ? value.map(clone) : Object.fromEntries(Object.entries(value).map(([k, v]) => [k, clone(v)]));
  const isText = target => !!(target && (target.isContentEditable ||
    target.closest?.('input, textarea, select, [contenteditable="true"], [role="textbox"]')));
  const consume = event => { event.preventDefault(); event.stopImmediatePropagation(); };
  let owner = { surface: 'main', nodeId: null, zone: 'canvas', tool: null, selection: null };
  let active = null;
  const held = new Set();
  function claim(next) {
    if (active && (next.nodeId !== owner.nodeId || next.surface !== owner.surface)) active.cancel();
    owner = Object.assign({}, owner, next);
    return owner;
  }
  function zone(target) {
    if (isText(target)) return 'text';
    if (target?.closest?.('[data-interaction-zone]')) return target.closest('[data-interaction-zone]').dataset.interactionZone;
    if (target?.closest?.('[id*="timeline" i], .timeline')) return 'timeline';
    if (target?.closest?.('[id*="layer" i], [class*="layers"], [class*="layer-row"]')) return 'layers';
    if (target?.closest?.('[data-float-panel], .workflow-node-float-panel')) return 'properties';
    return 'artwork';
  }
  function history(read, restore, limit = 60) {
    const past = [], future = [];
    return {
      push(before) {
        const next = read();
        if (JSON.stringify(before) === JSON.stringify(next)) return false;
        past.push(clone(before));
        if (past.length > limit) past.shift();
        future.length = 0;
        return true;
      },
      undo() { if (!past.length) return false; future.push(clone(read())); restore(past.pop()); return true; },
      redo() { if (!future.length) return false; past.push(clone(read())); restore(future.pop()); return true; },
      clear() { past.length = future.length = 0; },
      get size() { return past.length; },
    };
  }
  function gesture(event, options) {
    if (active) active.cancel();
    const target = event.currentTarget || event.target;
    const win = target?.ownerDocument?.defaultView || root;
    const pointer = event.pointerId != null;
    const moveName = pointer ? 'pointermove' : 'mousemove';
    const upName = pointer ? 'pointerup' : 'mouseup';
    let done = false, last = event, observer = null;
    const accepts = e => !pointer || e.pointerId === event.pointerId;
    const move = e => { if (!done && accepts(e)) { last = e; options.move?.(e); } };
    const cleanup = () => {
      observer?.disconnect();
      win.removeEventListener(moveName, move, true);
      win.removeEventListener(upName, up, true);
      win.removeEventListener('pointercancel', cancelPointer, true);
      win.removeEventListener('blur', cancel);
      win.removeEventListener('keydown', key, true);
      win.removeEventListener('keyup', key, true);
      target?.removeEventListener?.('lostpointercapture', cancelPointer);
      if (active === api) active = null;
      if (pointer) { try { target.releasePointerCapture(event.pointerId); } catch (_) {} }
      options.finish?.();
    };
    const finish = cancelled => {
      if (done) return;
      done = true;
      cleanup();
      if (cancelled) options.cancel?.(); else options.commit?.(last);
    };
    const cancel = () => finish(true);
    const cancelPointer = e => { if (accepts(e)) cancel(); };
    const up = e => { if (accepts(e)) { last = e; finish(false); } };
    const key = e => {
      if (e.key === 'Escape' && e.type === 'keydown') { consume(e); cancel(); }
      else if (['Alt', 'Shift', 'Control', 'Meta'].includes(e.key)) {
        options.move?.({ clientX: last.clientX, clientY: last.clientY, pointerId: event.pointerId,
          shiftKey: e.shiftKey, altKey: e.altKey, ctrlKey: e.ctrlKey, metaKey: e.metaKey });
      }
    };
    const api = { cancel, commit: () => finish(false) };
    active = api;
    if (win.MutationObserver && target?.ownerDocument && target.isConnected) {
      observer = new win.MutationObserver(() => { if (!target.isConnected) cancel(); });
      observer.observe(target.ownerDocument, { childList: true, subtree: true });
    }
    win.addEventListener(moveName, move, true);
    win.addEventListener(upName, up, true);
    win.addEventListener('pointercancel', cancelPointer, true);
    win.addEventListener('blur', cancel);
    win.addEventListener('keydown', key, true);
    win.addEventListener('keyup', key, true);
    target?.addEventListener?.('lostpointercapture', cancelPointer);
    if (pointer) { try { target.setPointerCapture(event.pointerId); } catch (_) {} }
    return api;
  }
  function translateAnchor(anchor, dx, dy) {
    const next = Object.assign({}, anchor, { x: anchor.x + dx, y: anchor.y + dy });
    for (const [key, delta] of [['inX', dx], ['inY', dy], ['outX', dx], ['outY', dy]]) {
      if (anchor[key] != null) next[key] = anchor[key] + delta;
    }
    return next;
  }
  function constrain(dx, dy, shift) {
    return shift ? (Math.abs(dx) >= Math.abs(dy) ? { dx, dy: 0 } : { dx: 0, dy }) : { dx, dy };
  }
  function svgPoint(svg, x, y) {
    try {
      const p = svg.createSVGPoint(); p.x = x; p.y = y;
      const matrix = svg.getScreenCTM();
      if (matrix) return p.matrixTransform(matrix.inverse());
    } catch (_) {}
    return null;
  }
  function commands(definitions, context) {
    return {
      definitions,
      dispatch(e) {
        if (isText(e.target) || e.isComposing) return false;
        const command = definitions.find(c => c.match(e, context));
        if (!command) return false;
        consume(e);
        if (!command.enabled || command.enabled(context)) command.run(e, context);
        return true;
      },
      help: () => definitions.map(c => c.label + (c.shortcut ? ' (' + c.shortcut + ')' : '')).join('\n'),
    };
  }
  function frameScale() {
    try { const frame = root.frameElement; return frame ? frame.getBoundingClientRect().width / Math.max(1, frame.offsetWidth) : 1; }
    catch (_) { return 1; }
  }
  function installFrame() {
    if (!root.document || root.parent === root) return;
    const notify = e => {
      root.parent.postMessage({ type: 'woven:input-owner', zone: zone(e.target) }, '*');
    };
    root.document.addEventListener('pointerdown', notify, true);
    root.document.addEventListener('focusin', notify, true);
    // The transparent iframe backdrop only dismisses the node.
    root.document.addEventListener('pointerdown', e => {
      if (!root.document.body.classList.contains('detached-panels')) return;
      if (e.target === root.document.body || e.target === root.document.documentElement) {
        consume(e);
        root.parent.postMessage({ type: 'woven:input-release' }, '*');
        const prefix = { fonteditor: 'font', imageeditor: 'image', hyperframes: 'hyperframes', mmcomposer: 'mm' }[root.location.pathname.split('/').slice(-2)[0]];
        const nodeId = new URLSearchParams(root.location.search).get('nodeId');
        if (prefix) root.parent.postMessage({ type: prefix + ':deselect', nodeId }, '*');
      }
    }, true);
  }
  root.addEventListener?.('keydown', e => { if (!isText(e.target)) held.add(e.code || e.key); }, true);
  root.addEventListener?.('keyup', e => held.delete(e.code || e.key), true);
  root.addEventListener?.('blur', () => held.clear());
  root.document?.addEventListener('focusin', e => { if (isText(e.target)) held.clear(); });
  root.WovenInteraction = { clone, isText, consume, claim, zone, history, gesture, translateAnchor,
    constrain, svgPoint, commands, held, installFrame, frameScale, get owner() { return owner; },
    cancel() { if (!active) return false; active.cancel(); return true; } };
  if (typeof module !== 'undefined') module.exports = root.WovenInteraction;
})(typeof window !== 'undefined' ? window : globalThis);
