// Madzu GLB driver: loads a real 3D puppy model (madzu.glb) and animates it.
//  * If the model ships its own skeleton + clips, clips are mapped to pet states
//    by name (idle/walk/run/jump/sit/sleep...).
//  * If it is a static mesh (typical for image->3D models), it is AUTO-RIGGED here:
//    vertices are skinned to a small quadruped skeleton (body, head, tail, front legs,
//    ears) by region, and every action is animated procedurally.
// Optional madzu.json next to the model can override orientation / regions.
import * as THREE from 'three';
import { GLTFLoader } from './GLTFLoader.js';
import { MeshoptDecoder } from './meshopt_decoder.module.js';
import { makePerformer } from './madzu_perform.js';

const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

const CLIP_KEYS = {
  idle:  ['idle', 'breath', 'stand', 'wait'],
  walk:  ['walk', 'trot'],
  run:   ['run', 'gallop', 'sprint'],
  jump:  ['jump', 'hop', 'leap'],
  sit:   ['sit'],
  sleep: ['sleep', 'lie', 'lay', 'rest'],
  talk:  ['wave', 'bark', 'talk', 'happy', 'wag'],
  hi:    ['wave', 'hello', 'greet'],
  think: ['think', 'ponder'],
  point: ['point'],
  happy: ['happy', 'cheer'],
  excited: ['excit'],
  surprised: ['surpris', 'shock'],
  wink:  ['wink'],
  fly:   ['fly', 'hover'],
  land:  ['land'],
  dance: ['dance'],
  trot:  ['trot'],
};

export async function loadMadzu(scene, url, cfgUrl) {
  let cfg = {};
  try { const r = await fetch(cfgUrl); if (r.ok) cfg = await r.json(); } catch (e) { /* optional */ }
  const loader = new GLTFLoader();
  loader.setMeshoptDecoder(MeshoptDecoder);
  const gltf = await loader.loadAsync(url);
  const model = gltf.scene;
  // Z-up exports (trimesh/Blender raw): stand the model upright in three's Y-up world
  if (cfg.up === '+z') { const up = new THREE.Group(); up.rotation.x = -Math.PI / 2;
    while (model.children.length) up.add(model.children[0]); model.add(up); }

  // --- orientation: make the puppy face +X (the pet scene convention) ---
  // glTF convention is "front = +Z"; override with cfg.forward ("+x","-x","+z","-z").
  const fwd = cfg.forward || '+z';
  const yawFix = { '+x': 0, '-x': Math.PI, '+z': Math.PI / 2, '-z': -Math.PI / 2 }[fwd] ?? Math.PI / 2;
  const holder = new THREE.Group(); holder.rotation.y = yawFix; holder.add(model);
  const norm = new THREE.Group(); norm.add(holder);

  // normalise size: height -> cfg.height (default 1.9 scene units), feet on y=0, centred
  norm.updateMatrixWorld(true);
  let box = new THREE.Box3().setFromObject(norm);
  const size = box.getSize(new THREE.Vector3());
  const s = (cfg.height || 1.9) / Math.max(size.y, 1e-6);
  norm.scale.setScalar(s); norm.updateMatrixWorld(true);
  box = new THREE.Box3().setFromObject(norm);
  const c = box.getCenter(new THREE.Vector3());
  norm.position.set(-c.x, -box.min.y, -c.z); norm.updateMatrixWorld(true);

  model.traverse(o => { if (o.isMesh) { o.castShadow = false; o.frustumCulled = false;
    const ms = Array.isArray(o.material) ? o.material : [o.material];
    ms.forEach(m => { if (m && m.map) m.map.anisotropy = 4; }); } });

  const root = new THREE.Group(); root.add(norm); scene.add(root);
  if (typeof cfg.viewYaw === 'number') window.__madzuYaw = cfg.viewYaw;
  if (typeof cfg.viewYawRest === 'number') window.__madzuYawRest = cfg.viewYawRest;
  if (cfg.fill) {   // extra soft light for dark/glossy models (e.g. black+gold robot)
    const f = new THREE.DirectionalLight(0xffffff, cfg.fill); f.position.set(2, 3, 6); scene.add(f);
    scene.add(new THREE.AmbientLight(0xffffff, cfg.fill * 0.35)); }

  if (cfg.rig === 'parts') return partsRig(root, model, cfg);
  // clips drive either a skeleton or a node hierarchy (rigid robot parts)
  if (gltf.animations.length && !cfg.forceAutoRig)
    return clipDriver(root, model, gltf.animations, cfg, norm);
  return cfg.rig === 'biped' ? bipedRig(root, norm, cfg) : autoRig(root, norm, cfg);
}

// ---------------------------------------------------------------- clip driver
function clipDriver(root, model, clips, cfg = {}, norm = null) {
  const mixer = new THREE.AnimationMixer(model);
  const byState = {};
  // explicit map from madzu.json ("clips": {"hi": "Waving", ...}) wins over name guessing
  for (const [st, name] of Object.entries(cfg.clips || {})) {
    const clip = clips.find(cl => cl.name === name);
    if (clip) byState[st] = mixer.clipAction(clip);
  }
  for (const [st, keys] of Object.entries(CLIP_KEYS)) {
    if (byState[st]) continue;
    const clip = clips.find(cl => keys.some(k => cl.name.toLowerCase().includes(k)));
    if (clip) byState[st] = mixer.clipAction(clip);
  }
  // borrow a near clip when the model lacks one (e.g. no Sleep clip -> rest in the Sit pose)
  if (!byState.sleep && byState.sit) byState.sleep = byState.sit;
  if (!byState.sit && byState.sleep) byState.sit = byState.sleep;
  if (!byState.run) byState.run = byState.trot || null;
  if (!byState.hi) byState.hi = byState.talk || null;
  const fallback = byState.idle || mixer.clipAction(clips[0]);
  // one-shot reactions play once and hold their last pose until the state changes
  for (const st of cfg.once || []) if (byState[st]) {
    byState[st].setLoop(THREE.LoopOnce, 1); byState[st].clampWhenFinished = true; }
  // "lay": lie the whole model down (e.g. sleep) when its clip only sleeps standing up
  const lay = new THREE.Group(), perfGroup = new THREE.Group();
  if (norm && (cfg.lieDown || cfg.perform)) { root.add(perfGroup); perfGroup.add(lay); lay.add(norm); }
  // performance layer: bigger, livelier actions on top of the clips (madzu_perform.js)
  const perf = cfg.perform && norm ? makePerformer(model, perfGroup) : null;
  const L = cfg.lieDown || {};
  let lie = 0;
  let cur = null, seq = 0, seqPrev = 0; const clock = new THREE.Clock();
  return {
    kind: 'clips', root, cfg, clips: clips.map(c => c.name), states: Object.keys(byState),
    has: st => !!byState[st],
    update(st, ctx) {
      const busy = st === 'walk' || st === 'run' || st === 'sleep' || st === 'jump';
      const key = (ctx.talking && !busy && !ctx.acting && byState.talk) ? 'talk' : st;
      const want = byState[key] || (st === 'run' && byState.walk) || fallback;
      if (want !== cur) { want.reset().fadeIn(0.25).play(); if (cur) cur.fadeOut(0.25); cur = want; }
      else if (ctx.actSeq !== seq && ctx.acting) want.reset().play();   // same reaction asked again
      seq = ctx.actSeq;
      want.timeScale = st === 'sleep' && want === byState.sit ? 0.35 : 1;
      const dt = Math.min(clock.getDelta(), 0.1);
      mixer.update(dt);
      if (perf && perf.ok) perf.apply(key, dt, ctx.acting && ctx.actSeq !== seqPrev, st === 'walk' || st === 'run', ctx.face || 1);
      seqPrev = ctx.actSeq;
      // root motion extras that clips rarely include
      root.position.y = ctx.jumpY * (cfg.jumpLift ?? 1);
      if (!byState.walk && (st === 'walk' || st === 'run')) root.position.y += Math.abs(Math.sin(ctx.t * 0.3)) * 0.08;
      if (cfg.lieDown) {
        lie += ((st === 'sleep' ? 1 : 0) - lie) * 0.06;
        lay.rotation.set((L.x || 0) * lie, (L.y || 0) * lie, (L.z || 0) * lie);
        lay.position.set((L.px || 0) * lie, (L.py || 0) * lie, (L.pz || 0) * lie);
      }
    },
  };
}

// meshopt/quantized models store positions as int16 + node scale; skinning bakes need floats
function dequantize(g) {
  for (const name of ['position', 'normal']) {
    const at = g.attributes[name];
    if (!at || (at.array instanceof Float32Array && !at.isInterleavedBufferAttribute)) continue;
    const f = new Float32Array(at.count * at.itemSize);
    const get = [at.getX, at.getY, at.getZ, at.getW];
    for (let i = 0; i < at.count; i++) for (let k = 0; k < at.itemSize; k++) f[i * at.itemSize + k] = get[k].call(at, i);
    g.setAttribute(name, new THREE.BufferAttribute(f, at.itemSize));
  }
  return g;
}

// ---------------------------------------------------------------- shared: bake static meshes into rig space
function bakeMeshes(norm) {
  norm.updateMatrixWorld(true);
  const toRig = new THREE.Matrix4().copy(norm.parent.matrixWorld).invert();
  const out = [], bb = new THREE.Box3();
  norm.traverse(o => { if (o.isMesh && !o.isSkinnedMesh) {
    const g = dequantize(o.geometry.clone());
    g.applyMatrix4(new THREE.Matrix4().multiplyMatrices(toRig, o.matrixWorld));
    g.computeBoundingBox(); bb.union(g.boundingBox); out.push({ src: o, g }); } });
  return { baked: out, bb };
}

// ---------------------------------------------------------------- biped rig
// For upright creatures (e.g. the hooded hedgehog): pelvis, chest, head and two legs,
// skinned by height bands with soft blends. Faces +X in rig space.
function bipedRig(root, norm, cfg) {
  const { baked, bb } = bakeMeshes(norm);
  const H = bb.max.y - bb.min.y, Wd = bb.max.z - bb.min.z;
  const R = Object.assign({ legs: 0.24, chest: 0.4, neck: 0.62, hipZ: 0.2 }, cfg.regions || {});
  const cx = (bb.min.x + bb.max.x) / 2;
  const bRoot = new THREE.Bone();
  const bPelvis = new THREE.Bone(); bPelvis.position.set(cx, bb.min.y + H * R.legs, 0); bRoot.add(bPelvis);
  const bChest = new THREE.Bone(); bChest.position.set(0, H * (R.chest - R.legs), 0); bPelvis.add(bChest);
  const bHead = new THREE.Bone(); bHead.position.set(0, H * (R.neck - R.chest), 0); bChest.add(bHead);
  const bLegL = new THREE.Bone(); bLegL.position.set(0, 0, Wd * R.hipZ); bPelvis.add(bLegL);
  const bLegR = new THREE.Bone(); bLegR.position.set(0, 0, -Wd * R.hipZ); bPelvis.add(bLegR);
  const bones = [bRoot, bPelvis, bChest, bHead, bLegL, bLegR];
  const skel = new THREE.Skeleton(bones);
  const holder = new THREE.Group(); holder.add(bRoot);
  const tmp = new THREE.Vector3();
  for (const { src, g } of baked) {
    const p = g.attributes.position, n = p.count;
    const si = new Uint16Array(n * 4), sw = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) {
      tmp.fromBufferAttribute(p, i);
      const y = (tmp.y - bb.min.y) / H, z = tmp.z / (Wd * 0.5 || 1);
      const wLeg = 1 - smooth(R.legs - 0.08, R.legs + 0.05, y);
      const side = smooth(-0.25, 0.25, z);
      const wHead = smooth(R.neck - 0.06, R.neck + 0.06, y);
      const wChest = smooth(R.chest - 0.08, R.chest + 0.06, y) * (1 - wHead);
      const wLegL = wLeg * side, wLegR = wLeg * (1 - side);
      const wPelvis = Math.max(0, 1 - wLeg - wHead - wChest);
      const c = [[1, wPelvis], [2, wChest], [3, wHead], [4, wLegL], [5, wLegR]].sort((a, b) => b[1] - a[1]).slice(0, 4);
      const sum = c.reduce((a, k) => a + k[1], 0) || 1;
      c.forEach((k, j) => { si[i * 4 + j] = k[0]; sw[i * 4 + j] = k[1] / sum; });
    }
    g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(si, 4));
    g.setAttribute('skinWeight', new THREE.Float32BufferAttribute(sw, 4));
    const sm = new THREE.SkinnedMesh(g, src.material); sm.frustumCulled = false;
    holder.add(sm); holder.updateMatrixWorld(true); sm.bind(skel);
  }
  norm.visible = false; root.add(holder); holder.updateMatrixWorld(true);

  const rest = bones.map(b => b.quaternion.clone());
  const e = new THREE.Euler(), q = new THREE.Quaternion();
  const setRot = (b, i, x, y, z) => { e.set(x, y, z); b.quaternion.copy(rest[i]).multiply(q.setFromEuler(e)); };
  const pose = { sit: 0, sleep: 0, lean: 0 };
  // rig space: forward = +X, so forward lean = -Z rotation, side roll = X rotation
  return {
    kind: 'biped', root, bones: bones.length, size: { H, W: Wd },
    update(st, ctx) {
      const t = ctx.t, walking = st === 'walk' || st === 'run', running = st === 'run';
      const tg = { sit: st === 'sit' ? 1 : 0, sleep: st === 'sleep' ? 1 : 0, lean: running ? 1 : walking ? 0.4 : 0 };
      for (const k in pose) pose[k] += (tg[k] - pose[k]) * 0.08;
      const ph = t * (running ? 0.36 : 0.22);
      const breathe = Math.sin(t * (pose.sleep > 0.5 ? 0.035 : 0.06));
      // waddle: hop + squash/stretch + side roll
      const hop = walking ? Math.abs(Math.sin(ph)) * (running ? 0.07 : 0.035) * H : 0;
      const sq = walking ? 1 - (1 - Math.abs(Math.sin(ph))) * 0.05 : 1 + breathe * 0.015 - pose.sit * 0.06;
      holder.scale.set(1 / Math.sqrt(sq), sq, 1 / Math.sqrt(sq));
      holder.position.y = hop + ctx.jumpY - pose.sit * 0.03 * H - pose.sleep * 0.04 * H;
      const roll = walking ? Math.sin(ph) * (running ? 0.1 : 0.12) : Math.sin(t * 0.02) * 0.03;
      setRot(bPelvis, 1, roll, 0, -pose.lean * 0.18 - pose.sleep * 0.25);
      // chest: counter-sway, curls forward when asleep, bounces when talking
      const talk = ctx.talking ? Math.sin(t * 0.3) * 0.06 : 0;
      setRot(bChest, 2, -roll * 0.5, walking ? Math.sin(ph) * 0.08 : 0,
        -pose.sleep * 0.45 - pose.sit * 0.12 + breathe * 0.02 + talk);
      // head: curious looks in idle, nods when talking, tucks in asleep
      const look = (Math.sin(t * 0.013) * 0.4 + Math.sin(t * 0.031) * 0.12) * (1 - pose.sleep) * (walking ? 0.3 : 1);
      const tilt = Math.sin(t * 0.017 + 1) * 0.12 * (1 - pose.sleep);
      setRot(bHead, 3, tilt, look, -pose.sleep * 0.35 + (ctx.talking ? Math.sin(t * 0.4) * 0.1 : 0) + (walking ? Math.sin(ph * 2) * 0.04 : 0));
      // legs: alternate steps; sitting = knees forward
      const step = walking ? Math.sin(ph) * (running ? 0.6 : 0.42) : 0;
      setRot(bLegL, 4, 0, 0, step + pose.sit * 0.5 + pose.sleep * 0.7);
      setRot(bLegR, 5, 0, 0, -step + pose.sit * 0.5 + pose.sleep * 0.7);
    },
  };
}

// ---------------------------------------------------------------- auto rig
function autoRig(root, norm, cfg) {
  // collect meshes; bake each geometry into "rig space" (= norm's space, puppy faces +X, feet y=0)
  const meshes = [];
  norm.updateMatrixWorld(true);
  const toRig = new THREE.Matrix4().copy(norm.parent.matrixWorld).invert();
  norm.traverse(o => { if (o.isMesh && !o.isSkinnedMesh) meshes.push(o); });
  const bb = new THREE.Box3();
  const baked = meshes.map(m => {
    const g = dequantize(m.geometry.clone());
    g.applyMatrix4(new THREE.Matrix4().multiplyMatrices(toRig, m.matrixWorld));
    g.computeBoundingBox(); bb.union(g.boundingBox);
    return { src: m, g };
  });
  const H = bb.max.y - bb.min.y, L = bb.max.x - bb.min.x, Wd = bb.max.z - bb.min.z;
  const R = Object.assign({ neck: 0.58, tail: 0.30, legs: 0.30, legFront: 0.12, ear: 0.80, earSide: 0.22 }, cfg.regions || {});

  // find the head: highest-ish mass centre of the top slice
  const headC = new THREE.Vector3(), tmp = new THREE.Vector3(); let hn = 0;
  for (const { g } of baked) { const p = g.attributes.position;
    for (let i = 0; i < p.count; i += 7) { tmp.fromBufferAttribute(p, i);
      if (tmp.y > bb.min.y + H * (R.neck + 0.12)) { headC.add(tmp); hn++; } } }
  if (hn) headC.divideScalar(hn); else headC.set(bb.max.x - L * 0.25, bb.max.y - H * 0.25, 0);
  const neckY = bb.min.y + H * R.neck;

  // bones (rig space)
  const bRoot = new THREE.Bone(); bRoot.position.set(0, 0, 0);
  const bBody = new THREE.Bone(); bBody.position.set(0, H * 0.28, 0); bRoot.add(bBody);
  const bHead = new THREE.Bone(); bHead.position.set(headC.x - 0.0, neckY - bBody.position.y, 0); bBody.add(bHead);
  const tailX = bb.min.x + L * R.tail * 0.5;
  const bTail = new THREE.Bone(); bTail.position.set(tailX, H * 0.12 - bBody.position.y, 0); bBody.add(bTail);
  const legY = bb.min.y + H * R.legs;
  const legX = bb.max.x - L * 0.25;
  const bLegL = new THREE.Bone(); bLegL.position.set(legX, legY - bBody.position.y, Wd * 0.18); bBody.add(bLegL);
  const bLegR = new THREE.Bone(); bLegR.position.set(legX, legY - bBody.position.y, -Wd * 0.18); bBody.add(bLegR);
  const earY = bb.min.y + H * R.ear;
  const bEarL = new THREE.Bone(); bEarL.position.set(0, earY - neckY, Wd * R.earSide); bHead.add(bEarL);
  const bEarR = new THREE.Bone(); bEarR.position.set(0, earY - neckY, -Wd * R.earSide); bHead.add(bEarR);
  const bones = [bRoot, bBody, bHead, bTail, bLegL, bLegR, bEarL, bEarR];
  // 0 root 1 body 2 head 3 tail 4 legL 5 legR 6 earL 7 earR

  // skin weights by region (smooth blends so the fur never tears)
  const skel = new THREE.Skeleton(bones);
  const holder = new THREE.Group(); holder.add(bRoot);
  const hx = headC.x;
  for (const { src, g } of baked) {
    const p = g.attributes.position, n = p.count;
    const si = new Uint16Array(n * 4), sw = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) {
      tmp.fromBufferAttribute(p, i);
      const y = (tmp.y - bb.min.y) / H, x = (tmp.x - bb.min.x) / L, z = tmp.z / (Wd * 0.5 || 1);
      // head: above the neck, not the very back of the body
      let wHead = smooth(R.neck - 0.07, R.neck + 0.05, y) * smooth(0.05, 0.3, x);
      // ears: high + outside the skull, hang from head
      const side = Math.abs(z);
      const wEar = wHead * smooth(R.ear - 0.35, R.ear - 0.15, y) * smooth(0.45, 0.75, side) * (1 - smooth(R.ear + 0.05, R.ear + 0.15, y)) ;
      // tail: back end, low-mid height
      const wTail = (1 - smooth(R.tail * 0.5, R.tail, x)) * (1 - smooth(0.45, 0.6, y)) * (1 - wHead);
      // front legs: low + front half
      const wLeg = (1 - smooth(R.legs - 0.08, R.legs + 0.04, y)) * smooth(0.5 - R.legFront, 0.62, x) * (1 - wTail);
      const wHeadOnly = wHead * (1 - wEar * 0.9);
      const wEarL = z > 0 ? wEar * 0.9 : 0, wEarR = z < 0 ? wEar * 0.9 : 0;
      const wLegL = z > 0 ? wLeg : wLeg * 0.15, wLegR = z <= 0 ? wLeg : wLeg * 0.15;
      let wBody = Math.max(0, 1 - wHeadOnly - wEarL - wEarR - wTail - wLegL - wLegR);
      const cand = [[1, wBody], [2, wHeadOnly], [3, wTail], [4, wLegL], [5, wLegR], [6, wEarL], [7, wEarR]]
        .sort((a, b) => b[1] - a[1]).slice(0, 4);
      const sum = cand.reduce((a, c) => a + c[1], 0) || 1;
      cand.forEach((c, k) => { si[i * 4 + k] = c[0]; sw[i * 4 + k] = c[1] / sum; });
    }
    g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(si, 4));
    g.setAttribute('skinWeight', new THREE.Float32BufferAttribute(sw, 4));
    const sm = new THREE.SkinnedMesh(g, src.material);
    sm.frustumCulled = false;
    holder.add(sm);
    holder.updateMatrixWorld(true);
    sm.bind(skel);
  }
  norm.visible = false;               // original static meshes replaced by skinned copies
  root.add(holder); holder.updateMatrixWorld(true);

  const rest = bones.map(b => b.quaternion.clone());
  const restBodyY = bBody.position.y;
  let jawN = 0;
  const e = new THREE.Euler();
  const setRot = (b, i, x, y, z) => { e.set(x, y, z); b.quaternion.copy(rest[i]).multiply(new THREE.Quaternion().setFromEuler(e)); };
  const pose = { sit: 0, sleep: 0, pitch: 0, low: 0 };

  return {
    kind: 'autorig', root, bones: bones.length, size: { H, L, W: Wd },
    update(st, ctx) {
      const t = ctx.t, walking = st === 'walk' || st === 'run', running = st === 'run';
      const tgt = { sit: st === 'sit' ? 1 : 0, sleep: st === 'sleep' ? 1 : 0, pitch: running ? 0.08 : 0, low: st === 'sleep' ? 1 : 0 };
      for (const k in pose) pose[k] += (tgt[k] - pose[k]) * 0.08;
      const ph = t * (running ? 0.42 : 0.26);
      // hop-trot: bounce + squash/stretch on the whole body
      const hop = walking ? Math.abs(Math.sin(ph)) * (running ? 0.16 : 0.08) : 0;
      const breathe = Math.sin(t * 0.06);
      const squash = walking ? 1 - (1 - Math.abs(Math.sin(ph))) * 0.06 : 1 + breathe * 0.012;
      holder.scale.set(1 / Math.sqrt(squash), squash, 1 / Math.sqrt(squash));
      holder.position.y = hop + ctx.jumpY - pose.low * 0.05;
      bBody.position.y = restBodyY;
      setRot(bBody, 1, pose.sleep * 0.0, 0, -pose.pitch - pose.sleep * 0.12 + (walking ? Math.sin(ph * 2) * 0.03 : 0));
      // head: look around in idle, bob when walking, droop asleep, tilt when sitting/talking
      const look = Math.sin(t * 0.013) * 0.35 + Math.sin(t * 0.031) * 0.1;
      const talkNod = ctx.talking ? Math.sin(t * 0.35) * 0.08 : 0;
      setRot(bHead, 2,
        (pose.sit * 0.22 + (ctx.talking ? 0.15 : 0)) * Math.sin(t * 0.02 + 1) ,
        walking ? Math.sin(ph) * 0.06 : look * (1 - pose.sleep),
        -pose.sleep * 0.45 + talkNod + (walking ? Math.sin(ph + 0.6) * 0.07 : 0));
      // tail wag (fast when happy/walking/talking)
      const happy = walking || ctx.talking;
      const wag = Math.sin(t * (happy ? 0.55 : 0.18)) * (happy ? 0.55 : 0.25) * (1 - pose.sleep * 0.8);
      setRot(bTail, 3, 0, wag, 0);
      // front legs: alternate steps / paw lift
      const stepA = walking ? Math.sin(ph) * (running ? 0.55 : 0.4) : 0;
      setRot(bLegL, 4, 0, 0, stepA + pose.sleep * 0.6);
      setRot(bLegR, 5, 0, 0, -stepA + pose.sleep * 0.6);
      // ears flop with motion
      const flop = walking ? Math.sin(ph) * (running ? 0.3 : 0.18) : Math.sin(t * 0.04) * 0.05;
      setRot(bEarL, 6, flop, 0, 0);
      setRot(bEarR, 7, -flop, 0, 0);
      jawN = 0;
    },
  };
}

// ---------------------------------------------------------------- parts rig
// For robots built from rigid named parts (Torso/Head/LeftArm/LeftLeg/...):
// re-parent the parts under pivot joints and animate every pet state by hand.
// Model space is the original export space; cfg.axes says which local axes are
// up / forward (default trimesh Z-up, face toward -Y).
function partsRig(root, model, cfg) {
  model.updateMatrixWorld(true);
  const N = {}; model.traverse(o => { if (o.name) N[o.name] = o; });
  const need = ['Torso', 'Head', 'LeftArm', 'RightArm', 'LeftLeg', 'RightLeg'];
  const miss = need.filter(n => !N[n]); if (miss.length) throw new Error('parts rig: missing ' + miss.join(','));
  const space = N.Torso.parent;                    // the shared parent of all parts
  const J = cfg.joints || {};
  const joint = (name, at, parent) => { const j = new THREE.Object3D(); j.name = 'j_' + name;
    j.position.set(at[0], at[1], at[2]); space.add(j); j.updateMatrixWorld(true);
    if (parent) parent.attach(j);                  // pivots are given in model space
    return j; };
  const pv = (n, f) => (J[n] || f);
  const jBody = joint('body', pv('body', [0, 0, 1.0]));
  const jHead = joint('head', pv('head', [0, 0, 1.95]), jBody);
  const jArmL = joint('armL', pv('armL', [-0.55, 0, 1.74]), jBody);
  const jArmR = joint('armR', pv('armR', [0.55, 0, 1.74]), jBody);
  const jLegL = joint('legL', pv('legL', [-0.37, -0.04, 1.0]));
  const jLegR = joint('legR', pv('legR', [0.37, -0.04, 1.0]));
  const put = (j, names) => names.forEach(n => { if (N[n]) j.attach(N[n]); });
  put(jBody, ['Torso', 'Neck', 'LeftShoulder', 'RightShoulder']);
  put(jHead, ['Head', 'StatusLight']);
  put(jArmL, ['LeftArm']); put(jArmR, ['RightArm']);
  put(jLegL, ['LeftLeg', 'LeftFootGlow']); put(jLegR, ['RightLeg', 'RightFootGlow']);
  const jAll = joint('all', [0, 0, 0]); [jBody, jLegL, jLegR].forEach(j => jAll.attach(j));

  // ---- look: glossy pearl shell, slate joints, glowing cyan eyes/smile/lights
  const shell = new THREE.MeshPhysicalMaterial({ color: 0xf3f6fb, roughness: 0.32, metalness: 0.0, clearcoat: 1, clearcoatRoughness: 0.12, sheen: 0.3, sheenColor: new THREE.Color(0x9fe9ff) });
  const joints = new THREE.MeshPhysicalMaterial({ color: 0x101318, roughness: 0.18, metalness: 0.3, clearcoat: 1, clearcoatRoughness: 0.08 });
  const glow = new THREE.MeshStandardMaterial({ color: 0x14d2ff, emissive: 0x16c8ff, emissiveIntensity: 1.6, roughness: 0.2 });
  const faceGlow = new THREE.MeshBasicMaterial({ color: 0x3fe4ff });
  model.traverse(o => { if (!o.isMesh) return;
    if (!o.geometry.attributes.normal) o.geometry.computeVertexNormals();
    const m = o.material, emis = m && m.emissive && (m.emissive.r + m.emissive.g + m.emissive.b) > 0.05;
    o.material = emis ? glow : (m && m.name && m.name.indexOf('mat_') === 0 ? joints : shell); });
  // face: split the head into its parts (connected pieces) -> black glass visor,
  // glowing cyan eyes + smile beads, magenta cheeks, slate ear pods
  const visor = new THREE.MeshPhysicalMaterial({ color: 0x060b16, roughness: 0.08, metalness: 0.2, clearcoat: 1, clearcoatRoughness: 0.03 });
  const cheekMat = new THREE.MeshBasicMaterial({ color: 0xff4fd8, transparent: true, opacity: 0.75 });
  const headMesh = N.Head.isMesh ? N.Head : null; let faceMesh = null;
  if (headMesh && headMesh.geometry.index && cfg.faceGlow !== false) {
    const g = headMesh.geometry, P = g.attributes.position, ia = g.index.array, n = P.count;
    const par = new Int32Array(n); for (let i = 0; i < n; i++) par[i] = i;
    const f = x => { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; };
    for (let k = 0; k < ia.length; k += 3) { par[f(ia[k])] = f(ia[k + 1]); par[f(ia[k + 1])] = f(ia[k + 2]); }
    const comp = new Map();
    for (let v = 0; v < n; v++) { const r = f(v); let c = comp.get(r);
      if (!c) comp.set(r, c = { n: 0, min: new THREE.Vector3(1e9, 1e9, 1e9), max: new THREE.Vector3(-1e9, -1e9, -1e9) });
      c.n++; const x = P.getX(v), y = P.getY(v), z = P.getZ(v);
      c.min.set(Math.min(c.min.x, x), Math.min(c.min.y, y), Math.min(c.min.z, z)); c.max.set(Math.max(c.max.x, x), Math.max(c.max.y, y), Math.max(c.max.z, z)); }
    const box = new THREE.Box3().setFromBufferAttribute(P), H0 = box.max.y - box.min.y;
    // classes: 0 shell, 1 visor, 2 eyes/smile, 3 cheeks, 4 ear pods
    for (const c of comp.values()) { const front = c.min.y < box.min.y + H0 * 0.12, sz = c.max.clone().sub(c.min);
      c.cls = 0;
      if (front && sz.x > 0.6 && sz.y < H0 * 0.25) c.cls = 1;
      else if (front && c.n <= 60) c.cls = 2;
      else if (front && c.n <= 300) c.cls = 3;
      else if (c.min.x * c.max.x > 0 && Math.min(Math.abs(c.min.x), Math.abs(c.max.x)) > (box.max.x - box.min.x) * 0.3 && c.n > 300) c.cls = 4; }
    const lists = [[], [], [], [], []];
    for (let k = 0; k < ia.length; k += 3) lists[comp.get(f(ia[k])).cls].push(ia[k], ia[k + 1], ia[k + 2]);
    if (lists[1].length && lists[2].length) {
      const all = [].concat(...lists); g.setIndex(all); g.clearGroups(); let o = 0;
      lists.forEach((L, i) => { if (L.length) g.addGroup(o, L.length, i); o += L.length; });
      const hidden = new THREE.MeshBasicMaterial({ visible: false });
      headMesh.material = [shell, cfg.artFace ? hidden : visor, cfg.artFace ? hidden : faceGlow, cfg.artFace ? hidden : cheekMat, joints]; faceMesh = headMesh;
    }
  }
  // ---- art style (Dev's reference renders): wide black glass visor with happy arc eyes
  // + smile, black headphones with cyan rings, glowing chest ring, pink antenna light
  const eyesMat = new THREE.MeshBasicMaterial({ color: 0x6ff4ff });
  let eyeL = null, eyeR = null, smile = null;
  if (cfg.artFace && headMesh) {
    const RX = 0.82, RY = 0.68, RZ = 0.78;            // head ellipsoid radii (model space: x side, y back, z up)
    const onHead = (az, el, k) => new THREE.Vector3(Math.sin(az) * Math.cos(el) * RX * k, -Math.cos(az) * Math.cos(el) * RY * k, Math.sin(el) * RZ * k);
    // visor: rounded superellipse patch on the front of the head, top edge dips in the middle
    const vg = new THREE.PlaneGeometry(2, 2, 48, 24), vp = vg.attributes.position;
    for (let i = 0; i < vp.count; i++) {
      let u = vp.getX(i), v = vp.getY(i);
      u *= Math.pow(Math.max(0, 1 - Math.pow(Math.abs(v), 4)), 0.25);
      if (v > 0) v *= 1 - 0.2 * Math.exp(-Math.pow(u / 0.35, 2));
      const q = onHead(u * 1.02, v * 0.36 + 0.02, 1.012); vp.setXYZ(i, q.x, q.y, q.z); }
    vg.computeVertexNormals();
    const visorM = new THREE.Mesh(vg, new THREE.MeshPhysicalMaterial({ color: 0x05070c, roughness: 0.06, metalness: 0.1, clearcoat: 1, clearcoatRoughness: 0.02, side: THREE.DoubleSide }));
    headMesh.add(visorM);
    const arc = (c, e0, span, h, flip) => { const pts = [];
      for (let k = 0; k <= 16; k++) { const s2 = k / 8 - 1; pts.push(onHead(c + span * s2, e0 + flip * h * (1 - s2 * s2), 1.03)); }
      return new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 32, 0.03, 8, false), eyesMat); };
    eyeL = arc(-0.36, 0.06, 0.17, 0.09, 1); eyeR = arc(0.36, 0.06, 0.17, 0.09, 1); smile = arc(0, -0.15, 0.08, 0.05, -1);
    headMesh.add(eyeL, eyeR, smile);
    // headphones: cyan ring on each ear pod + black band arcs over the head
    const ringMat = new THREE.MeshBasicMaterial({ color: 0x3fe8ff });
    for (const sx of [-1, 1]) {
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.028, 12, 40), ringMat);
      ring.rotation.y = Math.PI / 2; ring.position.set(sx * 0.955, 0, 0); headMesh.add(ring);
}
    // chest ring
    if (N.Torso.isMesh) {
      const disk = new THREE.Mesh(new THREE.CircleGeometry(0.2, 40), new THREE.MeshPhysicalMaterial({ color: 0x07090e, roughness: 0.1, clearcoat: 1 }));
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.032, 12, 48), ringMat);
      for (const m of [disk, ring]) { m.rotation.x = Math.PI / 2; m.position.set(0, -0.56, 0.12); N.Torso.add(m); }
      disk.position.y = -0.555; }
    if (N.StatusLight && N.StatusLight.isMesh) N.StatusLight.material = new THREE.MeshBasicMaterial({ color: 0xff7be5 });
  }
  const glowLight = new THREE.PointLight(0x2fd8ff, 0.6, 3); jHead.add(glowLight); glowLight.position.set(0, -1.3, 0);

  const all = [jBody, jHead, jArmL, jArmR, jLegL, jLegR];
  const rest = all.map(j => ({ p: j.position.clone(), q: j.quaternion.clone() }));
  const e = new THREE.Euler(0, 0, 0, 'ZXY'), q = new THREE.Quaternion();
  // model axes (Z-up): pitch = X (+ tips the front/face down), roll = Y, yaw = Z
  const rot = (j, i, pitch, roll, yaw) => { e.set(pitch, roll, yaw); j.quaternion.copy(rest[i].q).multiply(q.setFromEuler(e)); };
  const pose = { sit: 0, sleep: 0, lean: 0, wave: 0, air: 0, dance: 0, walk: 0 };
  let wavePh = 0, walkPh = 0, last = null;
  return {
    kind: 'parts', root, parts: Object.keys(N).length, face: !!faceMesh,
    update(st, ctx) {
      const t = ctx.t, walking = st === 'walk' || st === 'run', running = st === 'run';
      const hi = (ctx.talking && !walking && st !== 'sleep') || st === 'talk';
      const tg = { sit: st === 'sit' ? 1 : 0, sleep: st === 'sleep' ? 1 : 0, lean: running ? 1 : walking ? 0.3 : 0,
        wave: hi ? 1 : 0, air: ctx.jumpY > 0.02 || st === 'jump' ? 1 : 0, dance: st === 'dance' ? 1 : 0, walk: walking ? 1 : 0 };
      const rate = { sleep: 0.05, sit: 0.08 };
      for (const k in pose) pose[k] += (tg[k] - pose[k]) * (rate[k] || 0.12);
      if (last !== null && walking) walkPh += running ? 0.3 : 0.17; last = t;
      const ph = walkPh, W = pose.walk;
      const breathe = Math.sin(t * (pose.sleep > 0.5 ? 0.03 : 0.055));
      const sw = Math.sin(ph) * W;
      // ---- whole body: lie down on its side to sleep (face toward the viewer), curled up
      const L = pose.sleep;
      // lie on its back, head to the side, face up toward the viewer's camera
      e.set(-L * Math.PI / 2, 0, L * Math.PI / 2); jAll.quaternion.setFromEuler(e); e.set(0, 0, 0);
      jAll.position.set(L * 1.5, 0, L * (0.66 + breathe * 0.012));
      // ---- body: double bounce per stride, hip sway, forward lean
      const bob = W * Math.abs(Math.cos(ph)) * (running ? 0.13 : 0.08) + (1 - W) * breathe * 0.02 * (1 - L);
      jBody.position.copy(rest[0].p); jBody.position.z += bob - pose.sit * 0.62 + pose.dance * Math.abs(Math.sin(t * 0.2)) * 0.12;
      const danceSway = pose.dance * Math.sin(t * 0.2);
      rot(jBody, 0, pose.lean * 0.17 - pose.sit * 0.05 + - pose.wave * 0.03,
        sw * 0.07 + danceSway * 0.14 + pose.wave * 0.05, sw * 0.12 + danceSway * 0.25);
      // ---- head: looks around idle, nods + tilts saying hi, tucks down asleep
      const look = (Math.sin(t * 0.012) * 0.45 + Math.sin(t * 0.029) * 0.12) * (1 - L) * (1 - W * 0.75) * (1 - pose.dance) * (1 - pose.wave);
      const tilt = Math.sin(t * 0.017 + 1) * 0.08 * (1 - L) + pose.dance * Math.sin(t * 0.2 + 1) * 0.22 + pose.wave * 0.16;
      const nod = ctx.talking ? Math.sin(t * 0.32) * 0.06 : 0;
      rot(jHead, 1, -L * 0.15 + nod - pose.air * 0.12 + W * Math.sin(ph * 2) * 0.04 - sw * 0.0, tilt, look - sw * 0.06);
      // ---- arms: natural counter-swing; ONE hand raised high waving "hi"; hands up when jumping/dancing; tucked asleep
      if (pose.wave > 0.01) wavePh += 0.2;
      const armSwing = sw * (running ? 0.95 : 0.65);
      const dA = pose.dance * (1.2 + Math.sin(t * 0.2) * 0.8), dB = pose.dance * (1.2 - Math.sin(t * 0.2) * 0.8);
      const idleArm = (1 - W) * breathe * 0.03;
      rot(jArmL, 2, armSwing - pose.sit * 0.45 - L * 0.15, pose.air * 1.0 + dA + 0.06 + idleArm, 0);
      const wv = pose.wave, wig = Math.sin(wavePh) * 0.35 * wv;
      rot(jArmR, 3, -armSwing * (1 - wv) - pose.sit * 0.45 * (1 - wv) - L * 0.15 + wv * 0.3,
        -(pose.air * 1.0 + dB + 0.06 + idleArm + wv * 2.45 + wig), 0);
      // ---- legs: long alternating stride; sit = straight out front; sleep = knees pulled up
      const stride = sw * (running ? 0.85 : 0.6);
      rot(jLegL, 4, -stride - pose.sit * 1.45 - L * 0.25 - pose.air * 0.4 - pose.dance * Math.max(0, Math.sin(t * 0.2)) * 0.6, 0, 0);
      rot(jLegR, 5, stride - pose.sit * 1.45 - L * 0.1 - pose.air * 0.1 - pose.dance * Math.max(0, -Math.sin(t * 0.2)) * 0.6, 0, 0);
      jLegL.position.copy(rest[4].p); jLegR.position.copy(rest[5].p);
      jLegL.position.z -= pose.sit * 0.62; jLegR.position.z -= pose.sit * 0.62;
      // a foot that swings forward lifts a little off the floor
      jLegL.position.z += W * Math.max(0, -Math.sin(ph)) * 0.08; jLegR.position.z += W * Math.max(0, Math.sin(ph)) * 0.08;
      // ---- lights: eyes breathe; asleep they dim to a slow pulse; saying hi they shine
      const lvl = L > 0.5 ? 0.25 + 0.2 * (0.5 + 0.5 * Math.sin(t * 0.035)) : (ctx.talking ? 0.9 + 0.1 * Math.sin(t * 0.9) : 0.92 + 0.08 * breathe);
      faceGlow.color.setRGB(0.3 * lvl, 0.92 * lvl, 1.0 * lvl); cheekMat.opacity = 0.35 + 0.45 * lvl;
      eyesMat.color.setRGB(0.45 * lvl, 0.96 * lvl, 1.0 * lvl);
      if (eyeL) { const es = L > 0.5 ? 0.35 : 1; eyeL.scale.z = eyeR.scale.z = es; }
      glow.emissiveIntensity = 0.6 + 1.2 * lvl;
      glowLight.intensity = 0.35 * lvl;
      root.position.y = ctx.jumpY;
    },
  };
}
