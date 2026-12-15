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

const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

const CLIP_KEYS = {
  idle:  ['idle', 'breath', 'stand', 'wait'],
  walk:  ['walk', 'trot'],
  run:   ['run', 'gallop', 'sprint'],
  jump:  ['jump', 'hop', 'leap'],
  sit:   ['sit'],
  sleep: ['sleep', 'lie', 'lay', 'rest'],
  talk:  ['wave', 'bark', 'talk', 'happy', 'wag'],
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
  if (cfg.fill) {   // extra soft light for dark/glossy models (e.g. black+gold robot)
    const f = new THREE.DirectionalLight(0xffffff, cfg.fill); f.position.set(2, 3, 6); scene.add(f);
    scene.add(new THREE.AmbientLight(0xffffff, cfg.fill * 0.35)); }

  // clips drive either a skeleton or a node hierarchy (rigid robot parts)
  if (gltf.animations.length && !cfg.forceAutoRig)
    return clipDriver(root, model, gltf.animations);
  return autoRig(root, norm, cfg);
}

// ---------------------------------------------------------------- clip driver
function clipDriver(root, model, clips) {
  const mixer = new THREE.AnimationMixer(model);
  const byState = {};
  for (const [st, keys] of Object.entries(CLIP_KEYS)) {
    const clip = clips.find(cl => keys.some(k => cl.name.toLowerCase().includes(k)));
    if (clip) byState[st] = mixer.clipAction(clip);
  }
  // borrow a near clip when the model lacks one (e.g. no Sleep clip -> rest in the Sit pose)
  if (!byState.sleep && byState.sit) byState.sleep = byState.sit;
  if (!byState.sit && byState.sleep) byState.sit = byState.sleep;
  if (!byState.run) byState.run = byState.trot || null;
  const fallback = byState.idle || mixer.clipAction(clips[0]);
  let cur = null; const clock = new THREE.Clock();
  return {
    kind: 'clips', root, clips: clips.map(c => c.name),
    update(st, ctx) {
      const key = (ctx.talking && st !== 'walk' && st !== 'run' && st !== 'sleep' && byState.talk) ? 'talk' : st;
      const want = byState[key] || (st === 'run' && byState.walk) || fallback;
      if (want !== cur) { want.reset().fadeIn(0.25).play(); if (cur) cur.fadeOut(0.25); cur = want; }
      want.timeScale = st === 'sleep' && want === byState.sit ? 0.35 : 1;
      mixer.update(clock.getDelta());
      // root motion extras that clips rarely include
      root.position.y = ctx.jumpY;
      if (!byState.walk && (st === 'walk' || st === 'run')) root.position.y += Math.abs(Math.sin(ctx.t * 0.3)) * 0.08;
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
    const g = m.geometry.clone();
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
