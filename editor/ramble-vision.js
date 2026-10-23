/* Ramble hand tracking - the vision engine behind the editor's Ramble mode.

   Wraps MediaPipe's GestureRecognizer (same pinned CDN build as
   tools/_shared/logicvision.js): its trained Closed_Fist / Open_Palm /
   Pointing_Up decide those poses, so they need no per-user thresholds.
   Falls back to the bare HandLandmarker with geometric poses. Keeps
   handedness + z and derives the rest:

     - anatomical left/right hands (handedness labels, mirror-corrected)
     - palm orientation up/down (2D chirality of the metacarpal fan, latched)
     - pinch (thumb-index distance, hysteresis pair, scale-normalized)
     - thumb-to-fingertip touch (menu selection)
     - pose: open / fist / point / partial (from the gesture model, else geometry)
     - fist shake (delete gesture)
     - one-euro smoothing per landmark, presence grace for dropped frames

   Emits one HandState per video frame:
     { t, left: HandFrame|null, right: HandFrame|null, source: "vision" }
   HandFrame = { landmarks:[21 x {x,y,z}], palm, pose, pinch:{active,dist,x,y},
                 thumbTouch, wrist, tips:{thumb,index,middle,ring,pinky},
                 extRatios:[index,middle,ring,pinky], curl, scale, vel:{x,y}, shake, stale }
   Coordinates are normalized DISPLAY space (0..1 of the video frame, already
   x-flipped when mirroring is on - consumers never handle mirror themselves).

   Fail-soft: if the CDN or model cannot load, start() resolves with
   ctl.status() === "failed" and never emits - the caller shows a visible
   "hand tracking unavailable" state. Never throws into the page. */

const CDN = {
  mpVision: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs',
  mpWasm: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm',
  gestureModel: 'https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task',
  handModel: 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task',
};

const DETECT_INTERVAL_MS = 28;   // every frame of a 30fps camera (no skipped frames = no extra lag)
const CONT_MAX_JUMP = 0.2;       // a hand moves less than this (frame widths) between two frames
const CONT_FLIP = 15;            // label votes against a hand's label before it flips
// A label vote counts only from a confident model on a hand that is not a
// fist: MediaPipe's handedness is close to a coin toss on a closed hand, and
// a flip mid-grab hands the grab to the other hand.
const CONT_VOTE_SCORE = 0.8;
const labelVotes = (d) => d.score >= CONT_VOTE_SCORE && !(d.gesture && d.gesture.name === 'Closed_Fist');

const DEFAULT_CONFIG = {
  // Pinch = thumbTip-indexTip distance normalized by the thumb DISTAL segment
  // (IP->tip, scaled x1.55 to keep familiar units), with the index proximal
  // phalanx as an occlusion floor. The thumb's distal bone sits at the SAME
  // DEPTH as the pinching tips, so close-to-camera perspective inflates the
  // numerator and denominator together and the ratio stays depth-invariant
  // (the old palm/phalanx references sat deeper and broke up close).
  // Relaxed open hand ~1.2-2.0, actual pinch ~0.2-0.5.
  pinchOn: 0.7,
  pinchOff: 1.05,
  // Relative release: while pinched, remember the tightest gap seen; the gap
  // growing past (tightest x releaseRatio) is a release regardless of the
  // absolute band - self-calibrating per pinch and per hand height.
  releaseRatio: 1.7,
  // Consecutive frames under pinchOn required to engage (debounces the
  // single-frame flickers occluded top-down hands produce).
  pinchOnFrames: 2,
  // One-euro smoothing of the pinch distance itself (lighter than the
  // landmark filters, so a pinch still lands within a frame or two).
  pinchEuroMinCutoff: 4,
  pinchEuroBeta: 0.5,
  // Pointing (see trackerUpdate): index straightness to start / keep a point
  // (tip-to-knuckle over the three bones laid end to end, 1 = dead straight),
  // and the straightness under which another finger counts as folded.
  pointStraightOn: 0.9,
  pointStraightOff: 0.82,
  pointFoldMax: 0.75,
  pointFrames: 2,
  // Palm-up release factor: with the palm toward an overhead camera the
  // fingertips point AT the lens and their estimated positions stay glued
  // together after a real release. Scale the release threshold down so the
  // pinch lets go sooner in that orientation.
  pinchOffUpFactor: 0.72,
  // No pinch ENGAGEMENT while edge-on or this soon after a palm flip - the
  // rotating hand's collapsed landmarks read as phantom pinches. Kept SHORT:
  // the edge-on state already covers the rotation itself, and a long tail
  // reads as post-flip deadness when pinching right after a flip.
  flipGuardMs: 100,
  // Thumb-to-fingertip touch (same phalanx normalization).
  touchOn: 0.55,
  touchOff: 0.85,
  // Palm flip must hold this long before we latch the new orientation.
  palmLatchMs: 150,
  // Extended-finger test: tip must be this factor further from the wrist than
  // its PIP joint to count as extended (rotation-invariant).
  extendFactor: 1.12,
  // Landmarks-only fallback (the gesture model failed to load): a hand whose
  // curl (see trackerUpdate) is at or under this is a fist.
  fistCurl: 1.3,
  // Minimum score for MediaPipe's own gesture (Closed_Fist, Open_Palm, ...).
  gestureMinScore: 0.5,
  // Shake: >= shakeReversals sign flips of wrist velocity within shakeWindowMs,
  // each swing at least shakeAmp (normalized units), fist pose required.
  shakeWindowMs: 600,
  shakeReversals: 3,
  shakeAmp: 0.035,
  shakeCooldownMs: 500,
  // Presence grace: reuse the last frame (stale:true) for this long after the
  // detector loses a hand, so single-frame dropouts don't dismiss menus.
  graceMs: 200,
  // One-euro filter tuning. minCutoff lower = steadier at rest; beta higher =
  // snappier in motion. Speeds here are frame-widths per second (a hand moves
  // ~0.3-2), so beta must be large to matter: at 8 a moving hand is filtered
  // at ~4-18Hz (about a frame of lag), a resting one at 2Hz (steady). The old
  // 0.03 left every move at ~1.6Hz, which read as a pen trailing the hand.
  euroMinCutoff: 2,
  euroBeta: 8,
  euroDCutoff: 4,     // fast-reacting speed estimate, so a move is not filtered as rest at its start
  // Palm chirality sign per anatomical hand, for an UNMIRRORED feed. The 2D
  // cross product of (indexMcp - wrist) x (pinkyMcp - wrist) flips sign when
  // the palm turns; these pin which sign means "palm toward camera" (= palm
  // "up" under an overhead camera). Pinned empirically on a real desk camera:
  // when handedness labels were still swapped, the physical LEFT hand ran on
  // palmSignRight=+1 and gated correctly, so left=+1 / right=-1 are the true
  // anatomical signs. Override via setConfig (the HUD persists overrides).
  palmSignRight: -1,
  palmSignLeft: 1,
  // Handedness label swap. Detection always runs on the RAW camera frames
  // (CSS/display flips never change the pixels), and tasks-vision 0.10 labels
  // raw webcam feeds anatomically correctly in practice (verified on a real
  // desk camera), so auto (null) means NO swap. Override via setConfig if a
  // particular camera pipeline disagrees.
  swapHandedness: null,
};

const _esmCache = new Map();
function loadEsm(url) {
  if (_esmCache.has(url)) return _esmCache.get(url);
  const p = import(/* @vite-ignore */ url).then((m) => m).catch(() => null);
  _esmCache.set(url, p);
  return p;
}

// The detector: MediaPipe's GestureRecognizer when it loads - the same 21
// landmarks + handedness as HandLandmarker, plus a trained gesture per hand
// (Closed_Fist, Open_Palm, Pointing_Up, ...), so fist and open palm need no
// hand-tuned thresholds. Falls back to the bare HandLandmarker, whose poses
// come from finger geometry. { kind: 'gesture' | 'landmarks', detect }.
let _detectorPromise = null;
function ensureDetector() {
  if (_detectorPromise) return _detectorPromise;
  _detectorPromise = (async () => {
    try {
      const mod = await loadEsm(CDN.mpVision);
      if (!mod || !mod.FilesetResolver) return null;
      const fileset = await mod.FilesetResolver.forVisionTasks(CDN.mpWasm);
      if (mod.GestureRecognizer) {
        try {
          const gr = await mod.GestureRecognizer.createFromOptions(fileset, {
            baseOptions: { modelAssetPath: CDN.gestureModel, delegate: 'GPU' },
            runningMode: 'VIDEO',
            numHands: 2,
          });
          if (gr) return { kind: 'gesture', detect: (v, t) => gr.recognizeForVideo(v, t) };
        } catch (e) {}
      }
      if (!mod.HandLandmarker) return null;
      const lm = await mod.HandLandmarker.createFromOptions(fileset, {
        baseOptions: { modelAssetPath: CDN.handModel, delegate: 'GPU' },
        runningMode: 'VIDEO',
        numHands: 2,
      });
      return lm ? { kind: 'landmarks', detect: (v, t) => lm.detectForVideo(v, t) } : null;
    } catch (e) {
      return null;
    }
  })();
  return _detectorPromise;
}

/* ── one-euro filter ─────────────────────────────────────────────────────── */
function makeEuro(cfg) {
  // State per scalar channel: previous value + previous derivative.
  return { x: null, dx: 0, t: 0, cfg };
}
function euroAlpha(cutoff, dt) {
  const tau = 1 / (2 * Math.PI * cutoff);
  return 1 / (1 + tau / dt);
}
function euroStep(f, v, t) {
  if (f.x == null || t <= f.t) { f.x = v; f.dx = 0; f.t = t; return v; }
  const dt = Math.max(1e-3, (t - f.t) / 1000);
  const dv = (v - f.x) / dt;
  const aD = euroAlpha(f.cfg.euroDCutoff, dt);
  f.dx = f.dx + aD * (dv - f.dx);
  const cutoff = f.cfg.euroMinCutoff + f.cfg.euroBeta * Math.abs(f.dx);
  const a = euroAlpha(cutoff, dt);
  f.x = f.x + a * (v - f.x);
  f.t = t;
  return f.x;
}

const dist2 = (a, b) => {
  const dx = a.x - b.x, dy = a.y - b.y;
  return Math.sqrt(dx * dx + dy * dy);
};

/* Detections -> hands. dets: [{ label, score, c (palm centre), size, ... }]
   in display space; trackers: { left, right } (lastFrame, lastSeen,
   labelDisagree). Returns { left: det|null, right: det|null }.
   1. One hand found twice (MediaPipe does this with fists, often as a left
      AND a right): of two detections whose palms nearly coincide, keep the
      surer one.
   2. Labels by continuity: a detection close to where a hand was just seen
      keeps that hand's label (the per-frame left/right flickers, worst for a
      fist). The model's label decides for a newly seen hand, and wins over a
      track only after disagreeing for CONT_FLIP frames in a row. */
export function assignDetections(dets, trackers, now) {
  const sorted = dets.slice().sort((a, b) => b.score - a.score);
  const kept = [];
  for (const d of sorted) {
    if (kept.some((k) => dist2(k.c, d.c) < 0.6 * Math.max(k.size, d.size))) continue;
    kept.push(d);
  }
  const assigned = { left: null, right: null };
  const pairs = [];
  for (const hand of ['left', 'right']) {
    const tr = trackers[hand];
    if (!tr.lastFrame || now - tr.lastSeen > 400) continue;
    const pc = tr.lastFrame.landmarks[9];
    kept.forEach((d, di) => pairs.push({ hand, di, dist: dist2(pc, d.c) }));
  }
  pairs.sort((a, b) => a.dist - b.dist);
  const used = new Set();
  const byTrack = { left: false, right: false };
  for (const pr of pairs) {
    if (assigned[pr.hand] || used.has(pr.di) || pr.dist > CONT_MAX_JUMP) continue;
    const d = kept[pr.di];
    const tr = trackers[pr.hand];
    if (labelVotes(d)) tr.labelDisagree = d.label === pr.hand ? 0 : (tr.labelDisagree || 0) + 1;
    let hand = pr.hand;
    const other = hand === 'left' ? 'right' : 'left';
    const otherTracked = pairs.some((q) => q.hand === other && q.di !== pr.di && !used.has(q.di) && q.dist <= CONT_MAX_JUMP);
    if (tr.labelDisagree >= CONT_FLIP && !assigned[other] && !otherTracked) {
      // Persistently the other hand: hand the detection over and retire the
      // old track, so the next frame cannot match it straight back.
      trackerReset(tr);
      hand = other;
    }
    if (assigned[hand]) continue;
    assigned[hand] = d;
    if (hand === pr.hand) byTrack[hand] = true;
    used.add(pr.di);
  }
  // Both hands tracked and both persistently the other one (they came in
  // swapped): swap them together and restart both tracks where they are.
  if (byTrack.left && byTrack.right
    && (trackers.left.labelDisagree || 0) >= CONT_FLIP && (trackers.right.labelDisagree || 0) >= CONT_FLIP) {
    const l = assigned.left;
    assigned.left = assigned.right;
    assigned.right = l;
    trackerReset(trackers.left);
    trackerReset(trackers.right);
  }
  kept.forEach((d, di) => {
    if (used.has(di)) return;
    const other = d.label === 'left' ? 'right' : 'left';
    const hand = !assigned[d.label] ? d.label : (!assigned[other] ? other : null);
    if (!hand) return;
    assigned[hand] = d;
    used.add(di);
  });
  return assigned;
}

/* Per-hand tracker: smoothing filters + latched gesture state. */
function makeHandTracker(cfg) {
  return {
    cfg,
    filters: null,          // [21 x {x,y,z}] one-euro filters
    lastFrame: null,        // last emitted HandFrame
    lastSeen: 0,            // last time the detector actually saw this hand
    palm: 'down',
    palmCandidate: null,    // { value, since }
    pinchActive: false,
    pinchOnStreak: 0,       // consecutive frames under pinchOn (debounce)
    pinchMin: 0,            // tightest gap of the current pinch (relative release)
    pinchEuro: null,        // one-euro filter on the pinch distance
    pointActive: false,     // pointing, with hysteresis + debounce
    pointStreak: 0,
    lastPalmFlipAt: 0,      // pinch-engage guard window after a flip
    thumbTouch: null,
    prevWrist: null,        // { x, y, t } smoothed, for velocity
    vel: { x: 0, y: 0 },
    swings: [],             // [{ sign, t }] velocity sign flips for shake
    lastVelSign: 0,
    lastShakeAt: 0,
  };
}

function trackerReset(tr) {
  tr.filters = null;
  tr.lastFrame = null;
  tr.labelDisagree = 0;
  tr.palmCandidate = null;
  tr.pinchActive = false;
  tr.pinchEuro = null;
  tr.pointActive = false;
  tr.pointStreak = 0;
  tr.thumbTouch = null;
  tr.prevWrist = null;
  tr.vel = { x: 0, y: 0 };
  tr.swings = [];
  tr.lastVelSign = 0;
}

function trackerUpdate(tr, rawLm, t, hand, chiralitySign, gesture, world) {
  const cfg = tr.cfg;
  if (!tr.filters) {
    tr.filters = [];
    for (let i = 0; i < 21; i++) {
      tr.filters.push({ x: makeEuro(cfg), y: makeEuro(cfg), z: makeEuro(cfg) });
    }
  }
  const lm = new Array(21);
  for (let i = 0; i < 21; i++) {
    const r = rawLm[i] || { x: 0, y: 0, z: 0 };
    lm[i] = {
      x: euroStep(tr.filters[i].x, r.x, t),
      y: euroStep(tr.filters[i].y, r.y, t),
      z: euroStep(tr.filters[i].z, r.z || 0, t),
    };
  }
  const wrist = lm[0];
  const tips = { thumb: lm[4], index: lm[8], middle: lm[12], ring: lm[16], pinky: lm[20] };
  const scale = Math.max(1e-4, dist2(wrist, lm[9]));   // wrist -> middle MCP

  // Palm orientation: 2D cross of the metacarpal fan, sign pinned per hand.
  const v1 = { x: lm[5].x - wrist.x, y: lm[5].y - wrist.y };
  const v2 = { x: lm[17].x - wrist.x, y: lm[17].y - wrist.y };
  const cross = v1.x * v2.y - v1.y * v2.x;
  const sign = (hand === 'right' ? cfg.palmSignRight : cfg.palmSignLeft) * (chiralitySign || 1);
  const mag = Math.abs(cross) / (scale * scale);
  const edgeOn = mag <= 0.15;   // hand roughly side-on to the camera (mid-flip)
  if (!edgeOn) {
    const cand = (cross * sign > 0) ? 'up' : 'down';
    if (cand !== tr.palm) {
      if (!tr.palmCandidate || tr.palmCandidate.value !== cand) {
        tr.palmCandidate = { value: cand, since: t };
      } else if (t - tr.palmCandidate.since >= cfg.palmLatchMs) {
        tr.palm = cand;
        tr.palmCandidate = null;
        tr.lastPalmFlipAt = t;
      }
    } else {
      tr.palmCandidate = null;
    }
  }

  // Pose (rotation-invariant): extended = tip meaningfully further from the
  // wrist than its PIP joint. The raw ratios ride the frame so the setup flow
  // can measure the user's own fist and open hand.
  const ratio = (tipI, pipI) => dist2(lm[tipI], wrist) / Math.max(1e-4, dist2(lm[pipI], wrist));
  const extRatios = [ratio(8, 6), ratio(12, 10), ratio(16, 14), ratio(20, 18)];
  const extIndex = extRatios[0] > cfg.extendFactor, extMiddle = extRatios[1] > cfg.extendFactor;
  const extRing = extRatios[2] > cfg.extendFactor, extPinky = extRatios[3] > cfg.extendFactor;
  const extCount = (extIndex ? 1 : 0) + (extMiddle ? 1 : 0) + (extRing ? 1 : 0) + (extPinky ? 1 : 0);
  // Curl: fingertip-to-wrist over knuckle(MCP)-to-wrist, with depth, averaged
  // over the four fingers. Open ~1.7-2.0, fist ~0.8-1.1: a wide gap, and one
  // misread finger moves the mean a little instead of flipping the pose.
  const d3 = (a, b) => {
    const dx = a.x - b.x, dy = a.y - b.y, dz = (a.z || 0) - (b.z || 0);
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  };
  const curl = (d3(lm[8], wrist) / Math.max(1e-4, d3(lm[5], wrist))
    + d3(lm[12], wrist) / Math.max(1e-4, d3(lm[9], wrist))
    + d3(lm[16], wrist) / Math.max(1e-4, d3(lm[13], wrist))
    + d3(lm[20], wrist) / Math.max(1e-4, d3(lm[17], wrist))) / 4;
  // The trained gesture decides fist / open / point when the recognizer is
  // running (gesture !== undefined); finger geometry only fills in, and never
  // calls a fist on its own there.
  const gname = gesture && gesture.score >= (cfg.gestureMinScore || 0.5) ? gesture.name : null;
  let pose = 'partial';
  if (gname === 'Closed_Fist') pose = 'fist';
  else if (gname === 'Open_Palm') pose = 'open';
  else if (gname === 'Pointing_Up') pose = 'point';
  else if (gesture === undefined && curl <= cfg.fistCurl) pose = 'fist';
  else if (extCount >= 3) pose = 'open';
  else if (extIndex && extCount === 1) pose = 'point';

  // Pinch with hysteresis + engage debounce. The gap is measured in 3D on
  // the model's WORLD landmarks (metres, hand-centred, estimated with the
  // hidden fingers in mind) over the hand's own wrist-to-knuckle length, so
  // it holds when the pinch is seen end-on or in front of / behind the other
  // fingers, where the flat image distance collapses or jumps. x2 keeps the
  // familiar units (pinched ~0.3-0.5, relaxed ~1.4-2.2). Without world
  // landmarks: the image distance over the thumb's distal segment (see
  // DEFAULT_CONFIG). Smoothed lightly either way.
  const has3d = !!(world && world.length >= 21);
  const wd = (a, b) => {
    const dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  };
  let pinchRaw;
  if (has3d) {
    pinchRaw = 2 * wd(world[4], world[8]) / Math.max(1e-4, wd(world[0], world[9]));
  } else {
    const phalanx = Math.max(1e-4, dist2(lm[5], lm[6]));
    const thumbSeg = dist2(lm[3], lm[4]);
    const ref = Math.max(1e-4, Math.max(thumbSeg * 1.55, phalanx * 0.6));
    pinchRaw = dist2(tips.thumb, tips.index) / ref;
  }
  if (!tr.pinchEuro) {
    tr.pinchEuro = makeEuro({ euroMinCutoff: cfg.pinchEuroMinCutoff || 4, euroBeta: cfg.pinchEuroBeta || 0.5, euroDCutoff: 1 });
  }
  const pinchDist = euroStep(tr.pinchEuro, pinchRaw, t);

  // Pointing, measured in 3D on the world landmarks so it holds slanted or
  // aimed at the camera (MediaPipe's Pointing_Up only knows "up"): the index
  // straight and at least two of the other three fingers folded. Pointing_Up
  // itself also counts. Hysteresis on the straightness, a short debounce on
  // both edges.
  let indexStraight = null, pointNow;
  if (has3d) {
    const straight = (a, b, c, d) => wd(world[a], world[d])
      / Math.max(1e-4, wd(world[a], world[b]) + wd(world[b], world[c]) + wd(world[c], world[d]));
    indexStraight = straight(5, 6, 7, 8);
    const folded = (straight(9, 10, 11, 12) < cfg.pointFoldMax ? 1 : 0)
      + (straight(13, 14, 15, 16) < cfg.pointFoldMax ? 1 : 0)
      + (straight(17, 18, 19, 20) < cfg.pointFoldMax ? 1 : 0);
    pointNow = indexStraight >= (tr.pointActive ? cfg.pointStraightOff : cfg.pointStraightOn) && folded >= 2;
  } else {
    pointNow = extIndex && extCount === 1;
  }
  if (gname === 'Pointing_Up') pointNow = true;
  if (pointNow !== tr.pointActive) {
    tr.pointStreak += 1;
    if (tr.pointStreak >= Math.max(1, cfg.pointFrames || 1)) { tr.pointActive = pointNow; tr.pointStreak = 0; }
  } else {
    tr.pointStreak = 0;
  }
  const ref = Math.max(1e-4, Math.max(dist2(lm[3], lm[4]) * 1.55, dist2(lm[5], lm[6]) * 0.6));
  const absoluteOff = tr.palm === 'up'
    ? cfg.pinchOff * (cfg.pinchOffUpFactor || 1)
    : cfg.pinchOff;
  // Release fires on EITHER the absolute band or the relative one (gap grew
  // releaseRatio-fold past this pinch's tightest point), whichever is lower -
  // floored ABOVE the engage band, so a pinch hovering near it cannot flicker
  // off and straight back on.
  const relativeOff = Math.max(cfg.pinchOn * 1.1, (tr.pinchMin || 1) * (cfg.releaseRatio || 1.7));
  const offThreshold = Math.min(absoluteOff, relativeOff);
  // Never ENGAGE a pinch while the hand is edge-on or fresh out of a palm
  // flip: rotating hands collapse the landmarks and read as phantom pinches.
  // Already-active pinches are untouched (flip-and-keep-drawing still works).
  const flipGuard = edgeOn || (t - (tr.lastPalmFlipAt || 0) < (cfg.flipGuardMs || 250));
  if (tr.pinchActive) {
    tr.pinchMin = Math.min(tr.pinchMin || pinchDist, pinchDist);
    if (pinchDist > offThreshold) { tr.pinchActive = false; tr.pinchOnStreak = 0; tr.pinchMin = 0; }
  } else if (flipGuard) {
    tr.pinchOnStreak = 0;
  } else if (pinchDist < cfg.pinchOn) {
    tr.pinchOnStreak += 1;
    if (tr.pinchOnStreak >= Math.max(1, cfg.pinchOnFrames || 1)) {
      tr.pinchActive = true;
      tr.pinchMin = pinchDist;
    }
  } else {
    tr.pinchOnStreak = 0;
  }

  // Thumb-to-fingertip touch (nearest of the four, hysteresis on the held
  // one), on the same depth-invariant reference.
  const touchD = {
    index: dist2(tips.thumb, tips.index) / ref,
    middle: dist2(tips.thumb, tips.middle) / ref,
    ring: dist2(tips.thumb, tips.ring) / ref,
    pinky: dist2(tips.thumb, tips.pinky) / ref,
  };
  if (tr.thumbTouch && touchD[tr.thumbTouch] <= cfg.touchOff) {
    // keep the current touch until it clearly releases
  } else {
    tr.thumbTouch = null;
    let best = null, bestD = cfg.touchOn;
    for (const k of ['index', 'middle', 'ring', 'pinky']) {
      if (touchD[k] < bestD) { best = k; bestD = touchD[k]; }
    }
    tr.thumbTouch = best;
  }

  // Wrist velocity (normalized units/s) + shake detection.
  if (tr.prevWrist) {
    const dt = Math.max(1e-3, (t - tr.prevWrist.t) / 1000);
    tr.vel = { x: (wrist.x - tr.prevWrist.x) / dt, y: (wrist.y - tr.prevWrist.y) / dt };
  }
  tr.prevWrist = { x: wrist.x, y: wrist.y, t };
  let shake = false;
  if (pose === 'fist') {
    const speed = Math.abs(tr.vel.x) + Math.abs(tr.vel.y);
    const dom = Math.abs(tr.vel.x) >= Math.abs(tr.vel.y) ? tr.vel.x : tr.vel.y;
    const s = dom > 0 ? 1 : dom < 0 ? -1 : 0;
    if (s !== 0 && speed * 0.016 > cfg.shakeAmp) {   // per-frame amplitude proxy
      if (tr.lastVelSign !== 0 && s !== tr.lastVelSign) tr.swings.push({ t });
      tr.lastVelSign = s;
    }
    tr.swings = tr.swings.filter((sw) => t - sw.t <= cfg.shakeWindowMs);
    if (tr.swings.length >= cfg.shakeReversals && t - tr.lastShakeAt > cfg.shakeCooldownMs) {
      shake = true;
      tr.lastShakeAt = t;
      tr.swings = [];
    }
  } else {
    tr.swings = [];
    tr.lastVelSign = 0;
  }

  tr.lastSeen = t;
  tr.lastFrame = {
    landmarks: lm,
    palm: tr.palm,
    // Raw palm signal (chirality-adjusted, BEFORE the per-hand sign): the
    // calibration flow samples this to pin palmSignLeft/Right empirically.
    palmCross: (cross * (chiralitySign || 1)) / (scale * scale),
    pose,
    pinch: {
      active: tr.pinchActive,
      // solid = fingers still fully closed (below the ENGAGE band). Between
      // solid and released lies the hysteresis dead zone where a top-down
      // palm-up release hides; consumers freeze scrubbing there so a hidden
      // release can never drift a selection.
      solid: tr.pinchActive && pinchDist < cfg.pinchOn,
      dist: pinchDist,
      x: (tips.thumb.x + tips.index.x) / 2,
      y: (tips.thumb.y + tips.index.y) / 2,
    },
    // Pointing: active (debounced) and the index's 3D straightness. The
    // pen tip for point-to-draw is the index fingertip (tips.index).
    point: { active: tr.pointActive, straight: indexStraight },
    thumbTouch: tr.thumbTouch,
    wrist,
    tips,
    extRatios,
    curl,
    gesture: gesture || null,
    scale,
    vel: tr.vel,
    shake,
    stale: false,
  };
  return tr.lastFrame;
}

export const RambleVision = {
  async listCameras() {
    try {
      const list = await navigator.mediaDevices.enumerateDevices();
      return list.filter((d) => d.kind === 'videoinput')
        .map((d) => ({ deviceId: d.deviceId, label: d.label || 'Camera' }));
    } catch (e) {
      return [];
    }
  },

  /* Attach hand tracking to an already-playing <video>. The caller owns the
     camera stream (RambleView acquires it for the visible feed); this module
     only reads frames - no second getUserMedia.

     flipH / flipV mirror the DISPLAY (the caller flips the <video> with CSS);
     landmarks are emitted in that same display space, and palm chirality is
     sign-corrected when exactly one axis is flipped (a mirror flips winding;
     a 180-degree rotation does not). Anatomical handedness never changes with
     display flips - it is a property of the raw frame. */
  async start(opts) {
    const videoEl = opts.videoEl;
    const onFrame = opts.onFrame || (() => {});
    const cfg = Object.assign({}, DEFAULT_CONFIG, opts.config || {});
    let flipH = !!(opts.flipH != null ? opts.flipH : opts.mirror);
    let flipV = !!opts.flipV;
    let status = 'loading';
    let running = true;
    let paused = false;   // gestures switched off: no inference, no frames

    const trackers = { left: makeHandTracker(cfg), right: makeHandTracker(cfg) };
    let lastDetect = 0;
    let rvfcId = 0, rafId = 0;
    // rVFC only fires for frames the compositor actually presents. Ramble keeps
    // the <video> invisible (the picture is never shown), and a non-composited
    // video may stop firing it - so when rVFC goes quiet while the video is
    // playing, pace detection off rAF for the rest of the session.
    let rvfcLast = performance.now(), rvfcDead = false, rvfcWatch = 0;

    const detector = await ensureDetector();
    if (!detector) status = 'failed';
    else status = 'on';

    const swapNow = () => (cfg.swapHandedness == null ? false : !!cfg.swapHandedness);
    // Exactly one display flip inverts the winding the palm test reads.
    const chiralityAdjust = () => (flipH !== flipV ? -1 : 1);

    const step = (t) => {
      if (!running) return;
      schedule();
      if (paused || status !== 'on' || !videoEl || videoEl.readyState < 2) return;
      const now = performance.now();
      if (now - lastDetect < DETECT_INTERVAL_MS) return;
      lastDetect = now;
      let res = null;
      try { res = detector.detect(videoEl, now); } catch (e) { return; }
      const seen = { left: false, right: false };
      const lms = (res && res.landmarks) || [];
      const hands = (res && (res.handednesses || res.handedness)) || [];
      const gestures = detector.kind === 'gesture' ? ((res && res.gestures) || []) : null;
      const worlds = (res && res.worldLandmarks) || [];
      // Detections, normalized into display space (the same flips the
      // caller puts on the <video>, so consumers match what they see).
      let dets = [];
      for (let i = 0; i < lms.length; i++) {
        const cat = hands[i] && hands[i][0];
        if (!cat) continue;
        let label = String(cat.categoryName || cat.displayName || '').toLowerCase();
        if (label !== 'left' && label !== 'right') continue;
        if (swapNow()) label = label === 'left' ? 'right' : 'left';
        const raw = lms[i].map((p) => ({
          x: flipH ? 1 - p.x : p.x,
          y: flipV ? 1 - p.y : p.y,
          z: p.z || 0,
        }));
        // gesture: { name, score } | null with the recognizer, undefined without.
        let gesture;
        if (gestures) {
          const g = gestures[i] && gestures[i][0];
          gesture = g ? { name: String(g.categoryName || ''), score: Number(g.score) || 0 } : null;
        }
        dets.push({ label, score: Number(cat.score) || 0, raw, gesture, world: worlds[i],
          c: raw[9], size: Math.max(0.02, dist2(raw[0], raw[9])) });
      }
      const assigned = assignDetections(dets, trackers, now);
      for (const hand of ['left', 'right']) {
        const d = assigned[hand];
        if (!d) continue;
        seen[hand] = true;
        trackerUpdate(trackers[hand], d.raw, now, hand, chiralityAdjust(), d.gesture, d.world);
      }
      // Presence grace for unseen hands.
      const out = { t: now, left: null, right: null, source: 'vision' };
      for (const hand of ['left', 'right']) {
        const tr = trackers[hand];
        if (seen[hand]) {
          out[hand] = tr.lastFrame;
        } else if (tr.lastFrame && now - tr.lastSeen <= cfg.graceMs) {
          out[hand] = Object.assign({}, tr.lastFrame, { stale: true, shake: false });
        } else if (tr.lastFrame) {
          trackerReset(tr);
        }
      }
      onFrame(out);
    };

    const schedule = () => {
      if (!running) return;
      if (!rvfcDead && videoEl && typeof videoEl.requestVideoFrameCallback === 'function') {
        rvfcId = videoEl.requestVideoFrameCallback(() => { rvfcLast = performance.now(); step(); });
        if (!rvfcWatch) {
          // Grace starts now, not at start(): the model load above can take seconds.
          rvfcLast = performance.now();
          rvfcWatch = setInterval(() => {
            if (!running) { clearInterval(rvfcWatch); return; }
            if (videoEl.readyState >= 2 && !videoEl.paused && performance.now() - rvfcLast > 600) {
              rvfcDead = true;
              clearInterval(rvfcWatch);
              try { videoEl.cancelVideoFrameCallback(rvfcId); } catch (e) {}
              rafId = requestAnimationFrame(() => step());
            }
          }, 500);
        }
      } else {
        rafId = requestAnimationFrame(() => step());
      }
    };
    schedule();

    return {
      status: () => status,
      engine: () => (detector ? detector.kind : null),
      stop: () => {
        running = false;
        try { clearInterval(rvfcWatch); } catch (e) {}
        try { if (rvfcId && videoEl.cancelVideoFrameCallback) videoEl.cancelVideoFrameCallback(rvfcId); } catch (e) {}
        try { if (rafId) cancelAnimationFrame(rafId); } catch (e) {}
      },
      setMirror: (m) => { flipH = !!m; },
      setFlips: (f) => {
        if (f && f.h != null) flipH = !!f.h;
        if (f && f.v != null) flipV = !!f.v;
      },
      // Pausing skips inference (the camera keeps streaming, so resuming is
      // instant) and emits one empty frame so consumers drop the hands.
      setPaused: (p) => {
        const next = !!p;
        if (next === paused) return;
        paused = next;
        if (paused) {
          trackerReset(trackers.left);
          trackerReset(trackers.right);
          onFrame({ t: performance.now(), left: null, right: null, source: 'vision' });
        }
      },
      setConfig: (partial) => { Object.assign(cfg, partial || {}); },
      getConfig: () => Object.assign({}, cfg),
    };
  },
};

export default RambleVision;
