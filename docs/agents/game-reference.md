# Game build reference

Technical know-how for building one game-experience end to end: plan decisions, conventions, templates, thresholds and the traps that shipped broken builds.
The builder reads only the sections the current game needs; sections are ordered by concern, not by build order.
The machine seam (`window.__game`, facing, units) is fixed in [game-seam-contract.md](game-seam-contract.md); this file summarises it and never overrides it.

## 1. Plan decisions

Commit every decision below in the plan file (`source/<branch>/games/<gameId>/research.md`) before writing code, with `test-cases.json` next to it (10.4). Code follows the plan; a plan/code mismatch is a failure.

A game-experience is world + agency + objective + feedback loop: arcade play (throw, fling, collect, dodge, aim, streak) or care/companion games (feeding and caring for a pet). No objective means interactive media: get one committed. Do not pick the paradigm from how spatial the brief sounds; a feeding game can be top-down, 3D or a poked soft body.

### 1.1 Paradigm

| Paradigm | Best for | Render library | Camera |
|---|---|---|---|
| `2d-side` | traversal, momentum, gravity (platformer, pinball) | PixiJS (recommended) / Phaser / canvas2D | lerp follow + look-ahead; 2+ parallax tiers |
| `2d-topdown` | spatial puzzle, exploration, creatures to prod | PixiJS / Phaser / canvas2D | orthographic, damped follow; rotate only if needed |
| `3d-environment` | spatial presence + agency | three.js + InstancedMesh via scene-3d (12.1) | 1st/3rd-person, fixed or orbital, never static; static flat-lit (`MeshBasicMaterial`) 3D is really 2D |
| `iconographic-physics` | toys where the medium IS the system (Soda Constructor, Powder, Cloth Toy) | canvas2D + engine driving everything / regl | locked, or fluid bounds following active bodies |
| `hybrid` | e.g. 2D platformer with a 3D puzzle inside | composition (Pixi overlay over a three.js room) | per region |

- **Paradigm follows the vision.** When the brief names a game or genre, fetch how it actually presents, never recall: modern MOBAs are 3D under a fixed-angle camera, a chase-cam racer is 3D, a pixel platformer is 2D.
- **The reference check is unconditional.** A contract's camera field commits framing, not dimensionality (locked-camera 3D and 2D sprites fit the same prose); on a contradiction ask the user. A still plate cannot veto 3D either; read ambiguity toward genre canon.
- **Cost and perf never pick the paradigm.** Engineer perf inside it (InstancedMesh, DPR caps, entity budgets); a real vision-vs-60fps tension goes to the user. 3D characters are solvable (rigged generated meshes, procedural rigs, sprite characters in a 3D world).
- Justify the pick against the objective: a score-climbing runner suits `iconographic-physics` badly; a soft-body toy suits `3d-environment` badly.

### 1.2 Physics engine and tick

| Engine | Best for | Notes |
|---|---|---|
| matter.js | 2D rigid body (ragdoll, pinball, thrown objects) | the default 2D pick |
| planck.js | 2D precision arcs (Angry Birds-grade) | Box2D port, more accurate at scale |
| cannon-es | 3D rigid body (throwing, stacking, basic vehicle) | the default 3D pick |
| rapier3d-compat | 3D high entity counts + joints | wasm, much faster |
| custom verlet | soft body, cloth, rope, iconographic | about 80 lines |
| none | grid-snapped top-down (word puzzles, strategy boards) | the loop steps state |

Fixed physics step: 30 Hz cozy, 60 Hz snappy (default), 120 Hz precision (pinball, racing). Render 60 Hz rAF. Accumulator cap 0.25 s (spiral of death after a background tab).

### 1.3 Input modalities

| Modality | API | Feature shape |
|---|---|---|
| pointer / touch | PointerEvent (+ TouchEvent on Safari) | `{x, y, vx, vy, pressure, isDown, dragVector}` (+ touch list) |
| multi-touch | per-finger tracking | `{touches:[{id,x,y,vx,vy}], pinchScale, twistAngle}` |
| gyro | DeviceOrientationEvent, iOS 13+ `requestPermission()` from a gesture | `{alpha, beta, gamma, smoothedTilt}` |
| gamepad | `navigator.getGamepads()` polled per rAF | `{axes[], buttons[]}` |
| keyboard | `keydown/keyup` on `e.code`, never `e.key` | `{keysDown:Set<code>, moveAxis:{x,y}}`, held state polled per tick |

- Commit a gesture map with release semantics (drag = aim, release = throw, pinch = zoom, hold = charge).
- Mobile-primary games declare `pointer` as fallback even when gyro leads (users dismiss the prompt).
- **Keyboard is not optional on desktop avatar games** (character, vehicle, plane, ball): WASD + arrows, and it obliges a control table (section 2). An undeclared keyboard gets an improvised mapping, which is how inverted controls ship.

### 1.4 Objective shape (implementation: section 8)

| Shape | Scoring contract |
|---|---|
| score-climbing (runner, score attack) | `score += ev.value` per scoring event; beat the high score |
| progress-bar (fill to victory) | `progress = clamp(progress + d, 0, 1)` from events; 1.0 wins |
| streak (combo, no-fail) | `streak += 1` on success, reset on miss |
| time-attack | clock up or down; reach goal or beat best |
| collect-N | `collected.size === target.size` wins |
| survive | time is the score; collision or drain loses |
| win-condition | `gameState = 'won'` on a predicate |

Hybrids are fine. Also commit the win condition, the lose/restart condition and what reset looks like.

### 1.5 Juice register and pacing

| Register | Feel | Canon |
|---|---|---|
| restrained | clear but quiet transitions | chess timers, daily word puzzles, meditation games |
| paced | brief bloom, gentle shake, tonal audio per event | sliding tiles, spatial puzzles, farming games |
| juicy | Game Feel: particles + shake + bloom + audio + camera punch + hit-stop | arcade action and fast platformers |
| juice-overload | every event cascades | rhythm games, arena survival, arcade challenges |

`successFeel` decides ("meditative" restrained, "every throw feels weighty" juicy, "frantic" overload); if both are vague, ask the user. An approved art-direction motion plate binds the register to its observed energy band.

Pacing after Start: **meditative** 1.5-2 s settle before the hint, first scoring after 5-10 s, no fail pressure; **paced** hint within 0.5 s, first scoring within 1-3 s; **frantic** zero delay, pressure escalates from second 1. Implement as a `pacingDelay` constant + `state.pressureMultiplier` the loop reads.

### 1.6 Remaining commits

- **Living world**: at least one always-on motion: background drift, idle entities, camera micro-motion, ambient particles.
- **Perf budget**: 60 FPS, warn 45, block 30; peak entities, particles, bodies (world effects and juice share it).
- **Chrome** `minimal-peek` or `slice9`; **sprites** `procedural` or `raster-sprite` + inventory; **3D extras** (section 12).
- **References** (at least three, cited in the plan): the named game's presentation and controls, the engine's docs, a precedent in the same register, the Game Feel canon (Swink "Game Feel", Nijman "The Art of Screenshake"), Fiedler "Fix Your Timestep!".

## 2. Controls and camera

Control mapping is a convention, not a correctness property: nothing crashes when a person strafes like a car steers, so generic QA never catches it, yet it is the most visible way a correct build fails. Commit a machine-checkable table whenever the player steers an avatar (pure drag-physics pieces may rely on the gesture map).

### 2.1 Embodiment canon

Schemes attach to embodiments (what the player currently IS), not games: drive + walk means one table each plus a switch trigger, and the ENTIRE table swaps at the switch. Reusing one embodiment's table for another is the canonical failure.

| Embodiment | Canon | Classic trap |
|---|---|---|
| on-foot 3rd-person | WASD camera-relative; A/D STRAFE, never rotate heading; character faces its motion vector; pointer drag orbits camera | A/D on heading = tank controls |
| on-foot 1st-person | drag/mouse look owns yaw + pitch, pitch NOT inverted; WASD camera-relative | inverted pitch; entity-relative move with camera-relative look |
| car | W throttle along heading; S brake then reverse; A/D steer, gated on speed != 0 | turning at standstill; A/D as strafe; "fixing" the correct visual inversion while reversing |
| plane (arcade) | pitch inverted by convention (S = nose up); A/D = roll-bank OR flat yaw, commit which; throttle on separate keys | "fixing" the inversion; roll vs yaw left open |
| boat | like car; rudder authority scales with speed, response lags | car-crisp steering |
| top-down 2D | screen-relative identity | none |
| side-scroller | left/right screen-relative + jump | gravity-relative confusion on flips |
| drag-physics | the gesture map | missing release semantics |

Deviations (tank controls, inverted look) only as a genre commitment the user saw. For a named game, fetch its real controls per embodiment. Every natural-vs-inverted axis (pitch, orbit, zoom) gets an explicit sign and a one-line reason.

### 2.2 Axes anchor and table

Write the anchor first, using the seam convention (1 unit = 1 m, +Y up, yaw positive = counterclockwise from above). Mark every screen-side clause UNVERIFIED until the projection check (2.3).

```markdown
### Embodiment: car (active when state.player.mode === 'drive')
Anchor: +x east, +y up, +z south; yaw + = CCW from above. +x = screen-right at spawn (UNVERIFIED)
| input | frame | effect | sign assertion (snapshot) | gating |
| KeyW hold | entity | throttle | from rest, 0.5 s: speed > 0 AND displacement . forward > 0 | playing |
| KeyS hold | entity | brake, reverse | from forward: speed falls; from rest, 0.5 s: speed < 0 | playing |
| KeyA hold | entity | steer left | speed > 0, 0.5 s: yaw increases; path curves entity-left | speed != 0 |
| KeyD hold | entity | steer right | speed > 0, 0.5 s: yaw decreases; path curves entity-right | speed != 0 |
| KeyA reversing | entity | reverse-steer | speed < 0: nose swings screen-right (asserted so nobody "fixes" it) | speed < 0 |
```

### 2.3 The camera-mirror trap

The screen side of a world axis is a FACT about the rendered camera, never a convention. A three.js rig at `focus + (0, +y, -z)` looking toward +z renders world +x on the screen-LEFT. A build shipped left/right mirrored while every world-coordinate QA case passed: the predicates trusted the declared anchor.

```js
const o = new THREE.Vector3(0,0,0).project(camera);
const x = new THREE.Vector3(1,0,0).project(camera);  // x.x > o.x means +x is screen-right; same for +z
```

- Run it on the assembled camera before trusting the anchor (2D: compare the world-to-canvas transform). On a mismatch STOP and fix the single screen-to-world input seam, the anchor and every screen-relative predicate; a compass or predicates built on the false anchor validate the mirror.
- Screen-relative rows carry a screen-truth assertion (project the avatar before/after, assert `screen dx > 0`): an input seam can flip the world sign to match the camera, so only projection proves what the player sees.

### 2.4 Implementing

- Rows exactly: frame (camera-relative strafe and entity-relative steer are different code paths), sign, gating. Tune magnitudes, never semantics; "feels more natural" than the table is a bug.
- Input modules deliver raw signals; the loop applies frames, headings, gates, inversions.
- Sweep EVERY row per embodiment, incl. reverse-steer and a re-sweep after each switch: `__game.injectFakeInput('keyDown',{code:'KeyD'}); __game.tick(0.5);` then assert on `snapshot()`. Partial sweeps ship "W/S fixed, A/D still inverted". Repeat assembled (10.5).

## 3. World and rendering

1. **Full-bleed**: canvas `position:fixed; inset:0; width:100%; height:100%`, body `overflow:hidden; margin:0`. No max-width, card, padding, letterbox or chrome inside the world.
2. **No flat resting state**: screenshots at t=0 and t=2 s with no input must differ.
3. **Living**: the player arrives somewhere already alive.

- Expose `window.__world = { onFrame(state, alpha), onResize(w, h) }`. Ambient layers animate by TIME, not state: they move while paused, after a win, before input. Start an ambient rAF that calls `onFrame(window.__state ?? null, 0)` before the loop attaches.
- Quote the style cue and visual sensory target as the first script comment; audit palette, camera and particle density against them and the anti-patterns (no bloom + glow + chromatic aberration on a restrained brief).
- Interpolate bodies by `alpha` (5.2). Camera: smoothed lerp toward the player plus slight hand-held jitter.
- Draw particles from `feedback.serialize()`. `onResize` is idempotent: no texture leaks or doubled listeners, reuse the context.
- Reduced motion: ambient intensity -50%, no camera jitter, parallax periods 2x. Calmer, never still.
- 5 s at peak entities: average 45+ FPS (block below 30).
- Plates and backgrounds (always for 2D) come from the image pipeline into `plates/`; on failure ship procedural, listed under `// Known issues:`.

## 4. Physics

Surface (same for every engine): `createWorld()`, `createBody(world, spec)`, `step(world, dt) -> events`, `destroyBody`, `getBodyPose -> {x,y,angle,vx,vy}`, `applyImpulse(world, id, vec)`, `CATEGORIES`, `MASKS`.

- **Deterministic**: exactly the fixed dt; no `performance.now()`/`Date.now()` or unseeded random; sub-steps deterministic.
- **Zero allocation**: pool events, contacts, raycasts; 32 events per step (more only if the body budget says so), overflow drops.
- **Matrix** from the plan is the contract (a wrong mask fires the objective for the wrong reasons). **Labels** match what the objective resolves.
- **Bounds**: static walls (or wrap) so nothing escapes into silent drift. **Sleeping** on; perf falls fast past ~50 bodies without it.

```js
import * as Matter from 'https://cdn.jsdelivr.net/npm/matter-js@0.19.0/+esm';
export const CATEGORIES = { PLAYER:1, PROJECTILE:2, TARGET:4, OBSTACLE:8, COLLECTABLE:16, SENSOR:32 };
const C = CATEGORIES;
export const MASKS = { PLAYER: C.OBSTACLE|C.COLLECTABLE|C.TARGET|C.SENSOR,   // not PROJECTILE
  PROJECTILE: C.OBSTACLE|C.TARGET, TARGET: C.PLAYER|C.PROJECTILE, OBSTACLE: 0xFFFF,
  COLLECTABLE: C.PLAYER, SENSOR: C.PLAYER };
const _pool = Array.from({length:32}, () => ({bodyA:0, bodyB:0, point:{x:0,y:0}, intensity:0}));
let _n = 0;
export function createWorld() {
  const engine = Matter.Engine.create({ gravity: GRAVITY /* plan; zero for top-down */, enableSleeping:true,
    positionIterations:6, velocityIterations:4 });
  // + 4 static walls just outside worldBounds, labelled 'wall:*'
  Matter.Events.on(engine, 'collisionStart', e => {        // fires inside Engine.update
    for (const pr of e.pairs) { if (_n >= _pool.length) break;
      const ev = _pool[_n++]; ev.bodyA = pr.bodyA.id; ev.bodyB = pr.bodyB.id;
      ev.point.x = pr.collision.supports[0].x; ev.point.y = pr.collision.supports[0].y;
      ev.intensity = Math.min(1, pr.collision.depth / 5); }
  });
  return { engine, bodies: new Map() };
}
export function step(world, dt) {
  _n = 0; Matter.Engine.update(world.engine, dt * 1000);   // Matter takes ms
  return _pool.slice(0, _n);   // slice allocates: at high counts hand back pool + count
}
// createBody defaults: restitution 0.4, friction 0.3, density 0.001; collisionFilter from spec
```

Self-test: grep `step` for clocks and allocation, fire a synthetic impulse and see a collision event, check FPS at peak bodies.

## 5. Loop

### 5.1 Tick order

1. Drain the whole input queue (carry-over is laggy and non-deterministic).
2. Apply impulses per the gesture map and control tables.
3. `physics.step(dt)` -> collision events. (3D: then `window.__scene3d.step(state, alpha)`, 12.1.)
4. `objective.update(state, events, dt)` -> feedback events; `feedback.dispatch` each.
5. Spawn rules on a deterministic schedule (`state.t` or seeded PRNG, never raw `Math.random()`).
6. Win/lose check.

### 5.2 Accumulator

```js
const DT = 1 / TICK_HZ; let acc = 0, last = 0;
function frame(now) {
  acc += (now - last) / 1000; last = now;
  if (acc > 0.25) acc = 0.25;                       // spiral-of-death cap
  while (acc >= DT) { tick(DT); acc -= DT; }
  const alpha = acc / DT;
  window.__world?.onFrame?.(state, alpha); feedbackFrame(state, alpha); window.__overlay?.onFrame?.(state);
  requestAnimationFrame(frame);
}
export function start({ audioCtx } = {}) {
  bootstrapEntities(); if (audioCtx) feedbackInit(null, audioCtx);
  requestAnimationFrame(t => { last = t; requestAnimationFrame(frame); });
}
```

**Interpolation stamps are load-bearing.** Every `lerp(prev, cur, alpha)` reads a `prev` the TICK stamps each step on the same storage for every entity class (`b._px = b.pos.x` before moving), never a parallel per-slot array (later entity classes get read but never written). A never-stamped prev renders `pos * alpha`: that class flashes between origin and its true position while all state QA passes. Self-test: render one tick at `alpha=0` and `alpha=1`; no entity's fed position may differ by more than one tick of its max speed.

### 5.3 Rules

- No wall clock in `tick`; the accumulator owns time (variable step breaks physics at low framerate).
- Single writer per slice: objective writes `score/streak/progress/gameState`; physics writes bodies; the loop writes wiring (`t`, `player`).
- Zero allocation in `tick`: input queue capped at 32 (drop overflow, clear with `length = 0`), pooled collision and feedback events. Input events are shared scratch objects: copy what you need at push time.
- Reset leaks no bodies, audio nodes or particles (pause, reset, resume: body count equals bootstrap). 10 s at peak entities + particles: 45+ FPS average, below 30 blocks.
- `snapshot()` carries avatar pose + embodiment and every HUD-bound field at its exact documented path and shape (absolute `hp` + `maxHp` when the HUD formats numbers, not only `hp01`).

## 6. Input

Input modules emit raw events and never interpret them; callbacks emit and return. Budget input -> impulse -> render: 50 ms or less.

### 6.1 Pointer, touch, multi-touch

Events: `tap`, `dragStart/dragMove/dragEnd {id,x,y,vx,vy,dx,dy,totalDx,totalDy}`, `hold` (at threshold), `swipe {start,end,vx,vy,velocity,durationMs}`, `pinchStart/pinchMove {distance,scale,mid}`, `pinchEnd`. Thresholds: `HOLD_MS` 250 (precision puzzle 400, frantic 180), `SWIPE_MS` 350, `SWIPE_MIN` 80 px, tap/hold tolerance 8 px.

```js
const _e = { kind:'', id:0, x:0, y:0, vx:0, vy:0 /* ...every field above */ };  // one shared scratch event
function toWorld(cx, cy) {                       // fresh rect every call, no cached scale
  const r = canvas.getBoundingClientRect();
  return { x: (cx - r.left) / r.width * worldBounds.w, y: (cy - r.top) / r.height * worldBounds.h };
}
// down: unless paused, setPointerCapture; track start + e.timeStamp per id; dragStart; 2 down -> pinchStart
// move: v = d / max(1, dt) * 1000 px/s; dragMove; hold once if elapsed > HOLD_MS && moved < 8
// up:   releasePointerCapture; short + still -> tap; < SWIPE_MS + > SWIPE_MIN -> swipe; else dragEnd
for (const t of ['pointerup', 'pointercancel', 'pointerleave']) canvas.addEventListener(t, onUp);
canvas.addEventListener('contextmenu', e => e.preventDefault());
```

- One `pointerId` per finger in a Map; pinch only with exactly 2 down. The receiver consumes `_e` at once or copies it.
- Suppress `contextmenu`, `dragstart` on any `<img>`, and set `touch-action: none` in CSS (an inline `style.touchAction` from JS overrides it: audit computed style).
- Self-test: `canvas.dispatchEvent(new PointerEvent('pointerdown',{pointerId:1,clientX:100,clientY:100}))` fires `dragStart`; two ids fire `pinchStart`.

### 6.2 Keyboard

```js
const _e = { kind:'', code:'' };
export function attach(target, { onKey, isPaused, gameCodes }) {   // codes from the control tables
  const keysDown = new Set(), moveAxis = { x:0, y:0 };
  const has = (a, b) => keysDown.has(a) || keysDown.has(b);
  const recompute = () => {
    moveAxis.x = has('KeyD','ArrowRight') - has('KeyA','ArrowLeft');
    moveAxis.y = has('KeyW','ArrowUp') - has('KeyS','ArrowDown'); };
  const onDown = e => {
    if (!gameCodes.has(e.code)) return;   // never swallow keys the game does not use
    e.preventDefault();                   // arrows/space scroll the host page
    if (e.repeat || isPaused?.()) return; // auto-repeat is not a new press
    keysDown.add(e.code); recompute(); _e.kind = 'keyDown'; _e.code = e.code; onKey(_e); };
  const onUp = e => { if (!keysDown.delete(e.code)) return;
    recompute(); _e.kind = 'keyUp'; _e.code = e.code; onKey(_e); };
  const releaseAll = () => { keysDown.clear(); recompute(); };   // keyup never comes after focus loss
  addEventListener('keydown', onDown); addEventListener('keyup', onUp); addEventListener('blur', releaseAll);
  document.addEventListener('visibilitychange', () => document.hidden && releaseAll());
  return { getState: () => ({ keysDown, moveAxis }), detach() { /* remove listeners, releaseAll() */ } };
}
```

- `e.code` is the physical key (`KeyW` on QWERTY and AZERTY); `e.key` is `'z'` on AZERTY. One `e.key` movement binding is a block.
- Without `releaseAll` the avatar runs forever after a tab switch, iframe blur or devtools focus.
- No preventDefault before the game starts or while paused to a focusable menu; cmd+R, Tab, F12 keep working.
- `moveAxis` is raw (`y = 1` means forward keys held). No frames, gates or inversions: baked "car semantics" poison every other embodiment.
- Self-test: `keydown KeyW` gives `moveAxis.y === 1`; `blur` gives `keysDown.size === 0`; `repeat:true` emits nothing.

### 6.3 Gyro, gamepad, pointer lock

- Gyro: `requestPermission()` only inside the Start click (10.2); smooth tilt; keep the pointer fallback. Gamepad: poll once per rAF.
- Pointer lock is a privilege: sandboxed and nested iframes (editor frames, WKWebView, share pages) reject it. Keep a hold + drag look fallback, show "HOLD + DRAG TO LOOK" when lock is denied and mouse look was promised, and verify the drag turns the camera within one tick.

## 7. Feedback and juice

Particle pool, shake, punch, hit-stop, audio bus, flash. `dispatch(ev)` per objective event, `onFrame` advances, `serialize() -> {shakeOffset, punchZoom, particles, particleCount}` for the world to draw; never renders.

| Gain | restrained | paced | juicy | juice-overload |
|---|---|---|---|---|
| shake | 0.0 | 0.6 | 1.0 | 1.5 |
| particles | 0.0 | 0.5 | 1.0 | 1.6 |
| bloom | 0.0 | 0.4 | 1.0 | 1.4 |
| audio | 0.4 | 0.7 | 1.0 | 1.2 |
| hit-stop frames | 0 | 0 | 2 | 4 |

```js
const POOL_CAP = 1024;   // hard cap, overflow dropped
const _p = Array.from({length:POOL_CAP}, () => ({alive:0,x:0,y:0,vx:0,vy:0,life:0,maxLife:1,color:0,size:1}));
// emit(x,y,count,spec): n = min(count*PARTICLE_GAIN|0, POOL_CAP-alive); findDead() linear scan
// (free-list if it shows up in profiles); random angle, speed in [speedMin,speedMax]
const _shake = { amp:0, decay:6, x:0, y:0 };
const addShake = a => { _shake.amp = Math.min(_shake.amp + a * SHAKE_GAIN, 1); };
const _punch = { active:0, t:0, durMs:80, zoom:0 };          // punchZoom = zoom * (1 - t/durMs)
let _hitstop = 0;                                            // addHitstop: max(current, frames)
export function onFrame() {
  if (_hitstop > 0) { _hitstop--; return; }                  // freeze frames for emphasis
  // particles: life += 1/60, die at maxLife, integrate, vy += 200/60
  if (_shake.amp > 0.001) { _shake.amp *= Math.exp(-_shake.decay / 60);
    _shake.x = (Math.random() - .5) * _shake.amp * 30; _shake.y = (Math.random() - .5) * _shake.amp * 30;
  } else _shake.amp = _shake.x = _shake.y = 0;
  if (_punch.active && (_punch.t += 1000/60) >= _punch.durMs) _punch.active = 0;
}
// thump(freq, dur, gain): oscillator ramping exponentially to freq/2 over dur, gain envelope
// exponential to 0.001, through the fx bus; buses: fx -> master (gain = AUDIO_GAIN) -> destination
```

| Event (x intensity) | Particles | Shake / punch / hit-stop | Audio |
|---|---|---|---|
| collect | 24, speed 60-200, life 0.7 s | punch 0.03 | `thump(880, .12, .5)` |
| lose hit | 40, speed 80-260, life 1.0 s | shake 0.8, hit-stop per register | `thump(110, .4, .7)` |
| win | 6 x 80 from center, speed 200-600, life 1.4 s | shake 0.4, punch 0.06 | 5 ascending thumps from 440 Hz (+25% each) |

- The register table scales every output (restrained: no shake, ever); never hardcode gains.
- Zero allocation in `dispatch`, `emit`, `onFrame`; pool sized to the peak particle budget. The audio context comes from Start (10.2).
- "Weighty" = 150 Hz or below, long exponential decay, shake 0.8+, hit-stop so the impact registers. `thump(2000, .05, .2)` on a weighty brief fails the feel.
- Reduced motion: shake and particle gains x0.4, hit-stop 0, punch dampened.
- Grep for each anti-pattern ("bouncy easing": no `easeOutBack`/springs; "neon chromatic": no aberration; "white-noise hiss": no noise buffers). Audit each event against `successFeel`.
- A committed project sound direction overrides the table: its loudness plan is the gain budget, its clips play their events, its synth-fallback recipes cover the rest (all a plan-only run has), its music is the bed.
- Generated clips (audio-gen skill, ElevenLabs key) suit fixed one-shots: `decodeAudioData` at init, play through the fx bus. The synth stays for no-key and per-hit parametric cues.

## 8. Objective

Single source of truth for scoring, win, lose, progress, reset: `initialObjectiveState()`, `update(state, events, dt) -> feedbackEvents`, `serialize`, `resetForRound`, `WIN_CONDITION`, `LOSE_CONDITION`; `gameState` is `playing | won | lost | paused`.

```js
// successFeel: <verbatim>
export function update(state, events, dt) {
  if (state.gameState !== 'playing') return EMPTY;   // shared empty array, no allocation
  state.t += dt;
  // resolve labels -> lose / collect (dedupe by id) / win; emit pooled feedback events
  // { kind, position, intensity: 0.7 + 0.05 * state.streak }
}
export function resetForRound(s) {
  const hi = Math.max(s.hi, s.score); Object.assign(s, initialObjectiveState()); s.hi = hi; saveHi(hi);
}
function loadHi() { try { return Number(localStorage.getItem('hi:<gameId>')) || 0; } catch { return 0; } }
function saveHi(v) { try { localStorage.setItem('hi:<gameId>', String(v)); } catch {} }
```

- **Single writer**: only `update()` mutates `score/streak/progress/gameState`; physics and input emit, everyone else reads.
- **Visible**: what scores appears in `serialize()` for the HUD; hidden scoring gives the player no signal.
- **Reset keeps the high score.** Persist it (try/catch, never at module load) for score-climbing, streak, time-attack, survive; for win-condition and collect-N, document why not.
- **Intensity** 0..1 varies with streak, score or meaning; a flat 1.0 kills dynamic range.
- **Pool** feedback events (a fresh `[]` and literals per call break the zero-allocation tick).
- **successFeel is the rubric**: does scoring reward the promise, does winning pay off, does losing feel like consequence, not punishment? Never expand the objective beyond the commit.
- Trace act -> event -> update -> score -> feedback -> HUD, and lose -> end card -> reset.

## 9. Overlay and HUD

The HUD PEEKS at the edges of a full-bleed world: score in a corner at ~0.55 opacity, flashing to 1 for ~250 ms on change; best score fainter beneath; progress as a ~5 px edge bar; one control hint that hides after the first input or 6 s; an end card only when won/lost, tap to retry.

Never a card or fill behind the score, a top bar, a settings cog or menus, a leaderboard (host app), or a rect around the play area; slice9 (12.3) is the only carve-out.

- **Coverage**: visible HUD boxes during play total 12% of the viewport or less (the end card is exempt).
- **No layout thrash**: only `textContent` (on change), `setAttribute('width')`, classList, `style.transform/opacity`. Never `innerHTML`, never node re-creation per tick.
- **Colors**: `currentColor` and DS tokens (`var(--game-accent)`), no hard-coded hex.
- **Inline SVG** beside the world canvas, never its own iframe (events, sizing, tokens break). Container `pointer-events: none`, `auto` only on real controls.
- Reduced motion: transitions 1.5x longer. `reset()` restores the playing look.
- **Bound state is a contract.** List bound fields in a header comment and `console.warn` once per field missing on the first `onFrame`. Defaults only for decoration, never core stats: `pick(h.hp, maxHp)` pins a full bar when the loop spells it `hp01` (or feeds `abilities.*` while the HUD reads `items.*`), and state QA passes because the data is live under another name. Sweep at assembly (10.6).

## 10. Runtime assembly and harness

### 10.1 Layout and wiring

Files in `source/<branch>/games/<gameId>/`: `research.md`, `test-cases.json`, `runtime.html`, `seam.js`, `world.html` (2D), `loop.js`, `physics.js`, `objective.js`, `feedback.js`, `input-pointer.js`, `input-keyboard.js`, `overlay.svg` (inlined), `overlay.js`, `plates/`, `textures/`, `models/`; sprite sheets land in `source/<branch>/sprites/`.

Layers, all `position:absolute; inset:0` in a fixed `#stage`: world frame z 1; `.game-overlay` z 2 with `pointer-events:none` (`.ovl-end-card` back to `auto`); `#gesture-surface` z 3 with `touch-action:none; user-select:none`; `#start-gate` z 10.

- The host embeds `runtime.html` in an iframe (isolates modules, import map, WebGL state). Import map in `<head>` before the module script; imports resolve before `loop.start()`; the world frame loads in parallel with its own ambient loop.
- `onGesture` -> `loop.pushInputEvent`; the loop's rAF drives world, feedback, overlay; end-card click -> `loop.reset()`. No allocating wrappers around the rAF; logic lives in modules, the runtime is glue.
- The QA debug canvas (10.5) sits above the world, below the HUD, devtools only.

### 10.2 Two-gate permission and Start

Gate 1 is the host-side disclosure before the iframe loads; gate 2 is the in-frame Start. Before the click: no `AudioContext`, no `requestPermission()`, no loop, no gesture listeners (stray clicks must not start the game).

```js
startBtn.addEventListener('click', async () => {
  if (started) return; started = true;
  const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === 'suspended') await audioCtx.resume();
  if (typeof DeviceOrientationEvent?.requestPermission === 'function')
    try { await DeviceOrientationEvent.requestPermission(); } catch {}
  attachPointer(surface, { onGesture: ev => __loop.pushInputEvent(ev), isPaused: () => false, worldBounds });
  // keyboard / gyro / gamepad attach after their permissions resolve
  startGate.classList.add('is-gone'); __loop.start({ audioCtx });
  requestAnimationFrame(() => __overlay.showControlHint('<hint from gesture map>'));
});
```

Checks: neither call appears outside the handler; audio is undefined or `suspended` before the click, `running` after. Gate copy names what it unlocks ("sound + tilt", "tap to start"). Reduced motion: no gate fade, pacing delays 1.5x.

### 10.3 The harness

Copy `editor/kinds/game-seam.js` to `seam.js`, load it first, call `window.__seam.makeHarness(cfg)`; never hand-roll `window.__game` or edit the copy (QA re-syncs it). `cfg` binds the accessors below plus `avatarObject()` (3D) or `modelForward()` (2D, from sprite rotation) and `activeClip() -> {name, clock}`; games without a steerable avatar omit those and `snapshot().avatar`.

| Key | Requirement |
|---|---|
| `intents` | every intent in `test-cases.json`, the exact kinds the input layer emits |
| `injectFakeInput(kind, opts)` | works in every phase; `false` when ignored; never throws |
| `tick(seconds)` | deterministic fast-forward through the fixed step |
| `snapshot()` | `{phase, avatar:{pos:[x,y,z], forward:[x,z], speed}}` + embodiment + every HUD-bound field |
| `errors` | ring of last 10 `{message, stack, phase}`; no blanket try/catch hiding failures |
| `qa` | `modelForward()`, `animState()` (`clockAdvancing`), `debug(on)`, `spawnTarget(x,y,z,label)` |

Seam rules ([game-seam-contract.md](game-seam-contract.md), binding): models rest facing -Z (wrap a +Z mesh in a group rotated PI once); facing crosses as a forward vector, never an angle (`__seam.applyFacing`/`forwardToYaw`); 1 unit = 1 m, +Y up, yaw + CCW from above; handle lines copied verbatim with their caller; shared renderer values in one composer. The QA gate fails without `test-cases.json` or any key, then drives `move` 1 s and requires `dot(modelForward, moveDelta) > 0.5`, an advancing clip clock, stillness at rest and no errors: a model facing backwards or gliding with frozen legs passes every state check otherwise.

### 10.4 `test-cases.json`

Schema: [qa-test-cases.md](../features/qa-test-cases.md). `harness` = `window.__game`; `phases` with `phaseSetups` and `phaseExpr`; `intents`; `cases`: happy path, play-to-WIN and play-to-LOSE (end-card paths are classic unreached crash sites), restart after each; `matrix: {"auto": true}`; `abuse` (`spam-intents`, `pointer-storm`, `resize-cycle`, `long-idle`); `soak: {"seconds":30, "seed":<int>, "fastForward":true, "phase":"<main>"}`; `control-semantics` per row per embodiment; `hud-binding` per bound element.

### 10.5 Instruments and the assembled control sweep

Which way something turned is invisible in one screenshot unless the world is instrumented. `qa.debug(true)` draws (devtools only, never shipped):
- **Compass**: N/E/S/W + colored axis lines per the anchor; every screenshot describes itself.
- **Forward gizmo**: an arrow rigid with heading (a sphere or symmetric car looks the same both ways).
- **Breadcrumb trail**: a dot every ~100 ms, cap ~300, color switch per embodiment. Time becomes space: "W 1 s then D 1 s" paints a line then an arc bending the committed way.
2D draws in world coords; 3D projects through the camera.

Composition re-breaks correct mappings (camera on another frame, iframe axis flip, wrong space at attach). On the assembled runtime: (0) projection-verify the anchor (2.3); (1) per embodiment and row: reset, inject + tick, assert on `snapshot()`; (2) screen-truth deltas for screen-relative rows; (3) one trail + compass screenshot per directional pair, proof a heading variable cannot fake; (4) switch embodiments in-runtime and re-sweep. Every row, rerun in full whenever the harness is rebuilt.

### 10.6 HUD binding sweep

1. Diff the overlay's field list against a real `snapshot()`; a missing path blocks.
2. Mutate and assert every bound element (bars, score, timer, cooldown sweeps, objective banner, end card): drive the stat through a real path, assert the DOM changed (`textContent`, inline transform or attribute, banner text).
3. Sample across tasks: transitioned properties (`scaleX`) read stale inside one long evaluate. Await a rAF plus the transition, or assert on `textContent`.

### 10.7 Final self-check

Click Start, drive scripted gestures for 30 s, screenshot at t=0 (gate), 2, 10, 30 s, and ask honestly whether it delivers `successFeel`. Fix the responsible module (delays, deadzones, hint timing live in the runtime). Undriven screenshots are not evidence.

## 11. Host page boundary

Games own every gesture (`touch-action: none; overscroll-behavior: none; user-select: none`) and usually sit as the first-screen hero, so they collide with the host page where in-frame QA cannot look.

| Rule | Requirement |
|---|---|
| A height | `100vh` or fixed px, never `height: 100%` of an unbounded parent |
| B exit | mandatory for hero games: visible host `<a href="#next-section">` above the iframe, `pointer-events: auto` |
| C HUD budget | HUD containers `pointer-events: none`, `auto` only on real controls |
| D touch-action | `none` on the surface, which is why B is mandatory |
| E wheel | if the game owns wheel it preventDefaults; forward unconsumed wheel to the host |
| F capture | release on `pointerup`, `pointercancel`, `pointerleave`; a held capture kills end-card clicks and scroll |
| G intent | a quick downward swipe (attack) must not read as scroll: claim after 5-10 px, or consume `pointerdown` at once and route only `pointermove` deltas |
| allow | `allow="gyroscope; accelerometer"` for tilt, `autoplay` for audio |

```html
<section class="game-hero">  <!-- relative; height 100vh; overflow hidden -->
  <iframe class="game-mount" data-game="<gameId>" src="games/<gameId>/runtime.html"
          allow="gyroscope; accelerometer; autoplay"></iframe>  <!-- 100% x 100%, border 0 -->
  <a class="game-host-exit" href="#next-section">Skip</a>  <!-- absolute top-right, z 3, pointer-events auto -->
</section>
<script>  // game side, unconsumed wheel: parent.postMessage({type:'game-wheel', dy:e.deltaY}, '*')
addEventListener('message', e => e.data?.type === 'game-wheel' && scrollBy({ top: e.data.dy, behavior: 'instant' }));
</script>
```

| Symptom | Root cause | Fix |
|---|---|---|
| mobile user trapped / no drag under the HUD | missing exit / blanket `auto` HUD (each layer right alone) | rules B / C |
| exit visible but dead | decorative cue, `pointer-events: none` | real `<a>`, `pointer-events: auto` |
| end card or pause dead | fixed host nav above the HUD | fix z-index or move the chrome |
| desktop wheel does nothing | wheel trapped (mobile-first, desktop forgotten) | postMessage forwarding |
| scroll moves a tiny distance | smooth-scroll smears forwarded deltas | `behavior: 'instant'` |
| end card dead after a fling | capture leak | on cancel/leave release capture, clear drag/armed/active pointer |
| touch-action right in CSS, wrong live | inline `style.touchAction` from JS | audit computed style |
| fake UI behind the real one | art-direction plate (`_artdir`) shipped as keyart | zero `_artdir`/`artdirection` refs; commission keyart conditioned on the plate |

**QA recipe** on the host page (wait ~5 s for iframe, WebGL, preload): read the gesture surface's computed and inline `touchAction`, the exit's `pointer-events`/`href`, the HUD container's `pointer-events`, the iframe `allow`, and every `position: fixed` host element's z-index. After a drag in the game, `scrollBy({top: innerHeight + 200, behavior: 'instant'})` must move the page; `pointerdown` + `pointercancel` then a host link click must navigate. No console errors or 404s; the world is full-bleed, moving before input, responsive, objective visible.

**Fix levers**, in order: the game files (touch-action, capture cleanup, wheel forwarding, gesture threshold), the host HTML (real exit, HUD structure, z-index, wheel listener, `allow`), host CSS (pointer-events, z-index, smooth-scroll), rebuild the runtime last. A small inline widget may skip this pass with a recorded reason; a hero never.

## 12. 3D, sprites and slice9

### 12.1 3d-environment goes through scene-3d

Never hand-build a 3D world in one file (that gave an 800+ line world with a car of 15 boxes). `scene-3d-orchestrator` builds it in `host-driven` mode, each chunk standalone under one shared renderer and scale; low-poly is a register inside it, not a reason to skip it. Brief it with:
- `immersionHint: immersive-place`; `subsystemHints`, one per heavy chunk (terrain, buildings/props, hero vehicle, characters, vegetation, sky), never one chunk.
- `worldRuler`: 1 unit = 1 m plus 3-5 key dimensions in the world's nouns (street width, storey height, car length, human height).
- `drivenHandles`: the bodies physics moves (player vehicle, NPCs, dynamic props).
- Style cue, fidelity, art-direction contract, objective contract and juice register.
- Model route per subsystem by vision, gated by keys: hand-built when low-poly craft reaches the register, generated mesh (`3d-gen`: Meshy, fal Rodin) for depictive fidelity, a rig source for animated characters. A missing generator goes to the user, never a silent downgrade.

Game side: after `physics.step` the loop calls `window.__scene3d.step(state, alpha)` and reads `handles` (a host-driven scene runs no simulation rAF); pose crosses as `setPose(position, forward)`; `runtime.html` embeds the scene runtime instead of `world.html`. Copy shared renderer values (tone mapping, exposure, cel `gradientMap` bands, fog, env-dome hexes, bloom) verbatim with `// match scene3d composer`; a retune lands in both files in one change, and only the game's assembled runtime is evidence. Run the projection check (2.3).

3D extras (`editor/kinds/3D_CAPABILITIES.md`):
- `renderSource`: `three.js` (default); `three.js-webgpu` only for material-as-message worlds (async init rarely pays in a fast loop); `spline` only with an existing `.splinecode` (never synthesized or faked); `three.js+gltf` for generated hero meshes (30k tris max, keep baked PBR, rigged clips via `AnimationMixer`).
- `texturePolicy`: `none-flat | matcap-stylized | painted-plates | pbr-generated | pixel-lowres`; untextured gray under any other policy fails. Tileable prompt: "seamless tileable texture, flat top-down, even diffuse lighting, no shadows, no vignette, exact square"; `CanvasTexture` without an image model.
- `effectsBudget`: `none | ambient | rich | showcase` with named effects (water, cloth, grass/fur, particles), leaving headroom for juice.

### 12.2 Animated sprites

Use `raster-sprite` for recognisable, articulated characters (walker, creature, mascot) when the aesthetic is depictive and an image model is wired; never for abstract shapes (pinball, silhouettes, motes). Backgrounds, tiles, one-pose props are plain plates.

- Per-frame generations drift in identity. The `animated-sprite` node redraws ONE base plate pose by pose (subject-preserving i2i) and packs a strip sheet + TexturePacker/Aseprite atlas JSON (`source/<branch>/sprites/animated-sprite-<nodeId>.png`) in one daemon-side run.
- Generate sheets BEFORE world code, once the plate exists. It is one run, not optional grind; left for world-writing time it gets traded for procedural stand-ins.
- Inventory per entity: `entity`, `basePlate`, `facing` (required), `cycles[]` from `idle | walk | run | jump | attack | hit | turn | blink | spin` with `frameCount`, `frameRate`, grid, loop (seamless or play-once) and `endState` for play-once (e.g. "slumped flat on the ground" for `hit`).
- **Facing gate**: most sprite failures are art-side (briefed one facing, generated another, inherited by every frame). State the facing as the camera sees it ("seen from above, facing the bottom of the frame", "side profile facing right") verbatim in the plate prompt AND as the node's `facing` (per-cycle overrides allowed, e.g. `turn`). The plate is vision-checked before the sheet spend, the first frame before commit, `endState` on the last. On failure regenerate the plate and rerun; never drop the field or fall back to procedural because a gate rejected a plate.
- Procedural only with no image model or an unsupported cycle, listed under `// Known issues:`.
- `onFrame`: pick the cycle from state, advance by its `frameRate`, blit the atlas cell.

### 12.3 slice9 chrome

For 2D or iconographic paradigms with a pixel-art, retro, 8-bit, 16-bit JRPG or sci-fi HUD aesthetic, a framed panel is the idiom, built with slice9 `border-image`. Never for other aesthetics (it reads as broken layout).
- Not in the DS bundle: copy `editor/default-design-system/components/slice9.css`, `themes/slice9.css` and `assets/slice9/<skin>/` (`8bit`, `snes`, `scifi`, `cozy`) into the game; ornate skins come from the `slice9-frame` node. Set `data-theme="slice9" data-s9-skin="<skin>"`, use `.card`/`.btn`/`.input`, fix `--s9f-*` url() paths relative to the copy.
- Narrow carve-out: frame only the score/objective readout and the end card; the hint still fades, no permanent top bar, and a hand-rolled rounded `<rect>` is still a box.

## 13. Quality bar checklist

- [ ] **Plan**: paradigm checked against the real reference, not cost; objective, win/lose, keyboard (desktop avatars), control tables, juice, pacing, living motion, perf budget; `test-cases.json` with WIN/LOSE journeys, matrix, abuse, soak, control-semantics, hud-binding.
- [ ] **Controls**: tables verbatim; every row swept per embodiment incl. reverse-steer and post-switch; anchor projection-verified; screen-truth asserts; trail + compass shot per directional pair.
- [ ] **World**: full-bleed; t=0 vs t=2 s differ with no input; time-driven ambient; style cue quoted; idempotent resize; 45+ FPS at peak (block below 30).
- [ ] **Physics + loop**: no clock or unseeded random in `step`/`tick`; fixed dt; 0.25 s cap; zero allocation in hot paths; masks match plan; bounds; sleeping; tick-stamped interpolation; single writer; reset leaks nothing.
- [ ] **Input**: 50 ms or less; capture released on up/cancel/leave; pinch with exactly 2; `e.code`; blur/visibility release; `e.repeat` filtered; preventDefault on game codes only; raw axis; pointer-lock fallback.
- [ ] **Feedback**: register table drives all output; capped pool; audio only after Start; weighty = low, long, shaken, hit-stopped; reduced motion x0.4, no hit-stop.
- [ ] **Objective + HUD**: visible, single writer, varied intensity, hi-score kept; edge peek, 12% max, no boxes (slice9 only), tokens, inline SVG, no thrash, hint fades; missing fields warn; mutate-and-assert passes.
- [ ] **Runtime + host**: nothing before Start; `makeHarness` + seam test pass; host rules A-G, `allow`, no planning artefacts; 30 s driven successFeel check.
