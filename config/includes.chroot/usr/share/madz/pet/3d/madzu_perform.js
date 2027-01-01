// Madzu performance layer: makes every action big, clear and alive.
//
// The Kavasam robot's own clips carry great faces (eye/mouth swaps, Zzz, music
// notes) but their body motion is tiny: at desktop-pet size a wave or a point
// is a few pixels. This layer runs after the clip each frame and
//   1. exaggerates the clip's body motion (bone rotation away from the bind
//      pose is scaled per action, so the artist's timing is kept),
//   2. adds a hand-made pose on top for actions whose clip is weak (big
//      overhead wave, straight-arm point, hand-on-chin think, arms-up cheer...),
//   3. moves the whole body: hops, spins, leans, bounces, trembles.
// Bones are the Kavasam rig names (Shoulder_L, Elbow_R, Hip_L, Knee_R, ...);
// every "*_half" joint cap follows half its bone's rotation.
import * as THREE from 'three';

const BODY = ['Hips', 'Torso', 'Neck', 'Head', 'Shoulder_L', 'Shoulder_R', 'Elbow_L', 'Elbow_R',
  'Hand_L', 'Hand_R', 'Hip_L', 'Hip_R', 'Knee_L', 'Knee_R', 'Foot_L', 'Foot_R'];

const S = Math.sin, C = Math.cos, PI = Math.PI;
const clamp01 = x => Math.min(1, Math.max(0, x));
const ease = x => { x = clamp01(x); return x * x * (3 - 2 * x); };
// a hop: 0 -> h -> 0 between t0 and t0+d
const hop = (u, t0, d, h) => (u < t0 || u > t0 + d) ? 0 : h * S(PI * (u - t0) / d);

// Each action: amp = how much to exaggerate the clip, pose(u, ph) -> bone offsets
// (radians, local XYZ) and body motion {y, spin, lean, side, tx}.
// Poses are written for Madzu facing the user with its LEFT arm (screen right)
// doing the gesture; mirror() flips them when the target is on the other side.
// Calibrated on the Kavasam rig (arms are short next to the big helmet, so a
// raised hand must stay out at helmet-cheek height to be seen):
//   Shoulder_L Z +1.7 = arm up and out beside the helmet (R: Z -1.7)
//   Shoulder_L [-1.3, 0, 0.9] = straight-arm point to the side
//   Shoulder [-0.6, 0, ±0.6] + Elbow X -1.6 = fist under the chin
//   Shoulder [0.4, 0, ±0.9] + Elbow X -0.6 = open-arms shrug
export const ACTIONS = {
  idle: { amp: 1.4, pose: u => ({
    Head: [0.04 * S(u * 0.9), 0.3 * S(u * 0.45), 0.06 * S(u * 0.7)],
    Torso: [0, 0.06 * S(u * 0.45), 0],
    body: { y: 0.025 * Math.abs(S(u * 1.6)) },
  }) },
  walk: { amp: 1.8, pose: (u, ph) => ({
    Shoulder_L: [0, 0, 0.12], Shoulder_R: [0, 0, -0.12], Head: [0.06, 0, 0.04 * C(ph)],
    body: { y: 0.09 * Math.abs(S(ph)), lean: 0.08, side: 0.05 * S(ph) },
  }) },
  run: { amp: 2.0, pose: (u, ph) => ({
    Shoulder_L: [0, 0, 0.2], Shoulder_R: [0, 0, -0.2], Elbow_L: [-0.8, 0, 0], Elbow_R: [-0.8, 0, 0],
    Head: [0.12, 0, 0],
    body: { y: 0.18 * Math.abs(S(ph)), lean: 0.22, side: 0.06 * S(ph) },
  }) },
  // big wave: arm up beside the helmet swinging side to side, hop on "hi"
  hi: { abs: true, amp: 1.2, pose: u => {
    const w = ease(u / 0.3), sw = S(u * 10);
    return {
      Shoulder_L: [-0.15 * w, 0, (1.72 + 0.26 * sw) * w], Elbow_L: [0, 0, 0.35 * sw * w], Hand_L: [0, 0, 0.4 * sw * w],
      Shoulder_R: [0, 0, -0.1 * w],
      Head: [0, -0.12 * w, 0.1 * w], Torso: [0, -0.08 * w, 0],
      body: { y: hop(u, 0.02, 0.42, 0.3) + 0.025 * Math.abs(S(u * 5)), side: 0.06 * w },
    }; } },
  // turn toward the target, straight-arm point with a poke, then hold
  point: { abs: true, amp: 1.1, pose: u => {
    const w = ease(u / 0.28), poke = hop(u, 0.4, 0.3, 1) + 0.6 * hop(u, 0.85, 0.3, 1);
    return {
      Shoulder_L: [(-1.3 - 0.15 * poke) * w, 0, 0.9 * w], Elbow_L: [0.05 * w, 0, 0],
      Shoulder_R: [0.1 * w, 0, -0.2 * w], Elbow_R: [-0.5 * w, 0, 0],
      Torso: [0, 0.1 * w, 0], Head: [0, 0.2 * w, 0],
      body: { spin: 0, lean: (0.06 + 0.1 * poke) * w, tx: 0.08 * poke },
    }; } },
  // fist under the chin, other arm folded, head tilting, slow rock
  think: { abs: true, amp: 1.5, pose: u => {
    const w = ease(u / 0.4), r = S(u * 1.7);
    return {
      Shoulder_L: [-0.6 * w, 0, 0.6 * w], Elbow_L: [(-1.65 + 0.12 * S(u * 6)) * w, 0, 0],
      Shoulder_R: [-0.45 * w, 0, -0.25 * w], Elbow_R: [-1.35 * w, 0, 0],
      Head: [-0.06 * w, 0.07 * r * w, (0.12 + 0.04 * r) * w],
      Torso: [0, 0.06 * r * w, 0],
      body: { side: 0.045 * r * w, y: 0.015 * Math.abs(S(u * 1.7)) },
    }; } },
  // cheer: both arms up in a V, bouncing hops, a full spin at the start
  happy: { abs: true, amp: 2.0, pose: u => {
    const w = ease(u / 0.25), b = Math.abs(S(u * 7)), f = S(u * 14);
    return {
      Shoulder_L: [0, 0, (1.7 + 0.18 * f) * w], Shoulder_R: [0, 0, (-1.7 - 0.18 * f) * w],
      Elbow_L: [0, 0, 0.3 * w], Elbow_R: [0, 0, -0.3 * w],
      Hip_L: [-0.25 * b, 0, 0], Hip_R: [-0.25 * b, 0, 0], Knee_L: [0.5 * b, 0, 0], Knee_R: [0.5 * b, 0, 0],
      Head: [-0.1 * w, 0, 0.1 * S(u * 7)],
      body: { y: 0.26 * b * (u < 2.4 ? 1 : 0.35), spin: 2 * PI * ease((u - 0.05) / 0.85) },
    }; } },
  // fists under the chin, pumping, fast hops
  excited: { abs: true, amp: 2.2, pose: u => {
    const w = ease(u / 0.2), p = S(u * 13);
    return {
      Shoulder_L: [(-0.6 - 0.5 * p) * w, 0, 0.6 * w], Shoulder_R: [(-0.6 + 0.5 * p) * w, 0, -0.6 * w],
      Elbow_L: [-1.6 * w, 0, 0], Elbow_R: [-1.6 * w, 0, 0],
      Head: [-0.08 * w, 0, 0.1 * p],
      body: { y: 0.22 * Math.abs(S(u * 8.5)), side: 0.05 * p },
    }; } },
  // jump back with both arms flung up, then an open-arms shrug with a head shake
  surprised: { abs: true, amp: 1.8, pose: u => {
    const up = 1 - ease((u - 0.55) / 0.3), w = ease(u / 0.12), sh = 1 - up;
    return {
      Shoulder_L: [0.4 * sh * w, 0, (1.75 * up + 0.9 * sh) * w], Shoulder_R: [0.4 * sh * w, 0, (-1.75 * up - 0.9 * sh) * w],
      Elbow_L: [-0.6 * sh, 0, 0.2 * up], Elbow_R: [-0.6 * sh, 0, -0.2 * up],
      Head: [-0.2 * up * w, 0.3 * sh * S(u * 9) * Math.max(0, 1 - (u - 0.9) / 1.2), 0],
      body: { y: hop(u, 0, 0.42, 0.42), lean: -0.2 * up * w, tx: -0.3 * ease(u / 0.42) },
    }; } },
  // fist up near the cheek (thumbs up), head tilt, bounce
  wink: { abs: true, amp: 1.6, pose: u => {
    const w = ease(u / 0.3);
    return {
      Shoulder_L: [-0.9 * w, 0, 0.9 * w], Elbow_L: [-1.5 * w, 0, 0],
      Head: [0, -0.12 * w, 0.18 * w], Torso: [0, -0.12 * w, 0],
      body: { y: hop(u, 0.1, 0.35, 0.18) + 0.02 * Math.abs(S(u * 4)), side: 0.05 * w },
    }; } },
  // the clip dances; make it bigger: hip bounce, body sway and a spin every bar
  dance: { amp: 1.8, pose: u => {
    const b = Math.abs(S(u * 5.2)), bar = (u % 3.2) / 3.2;
    return {
      Hip_L: [-0.2 * b, 0, 0], Hip_R: [-0.2 * b, 0, 0], Knee_L: [0.45 * b, 0, 0], Knee_R: [0.45 * b, 0, 0],
      body: { y: 0.1 * b, side: 0.12 * S(u * 2.6), spin: bar > 0.75 ? 2 * PI * ease((bar - 0.75) / 0.25) : 0.35 * S(u * 2.6) },
    }; } },
  // explaining with both hands
  talk: { abs: true, amp: 1.5, pose: u => ({
    Shoulder_L: [-0.6 - 0.25 * S(u * 4), 0, 0.5], Elbow_L: [-1.0 - 0.3 * S(u * 4), 0, 0],
    Shoulder_R: [-0.5 - 0.2 * S(u * 4 + 1.6), 0, -0.45], Elbow_R: [-0.9, 0, 0],
    Head: [0.05 * S(u * 6), 0.1 * S(u * 1.5), 0.06 * S(u * 2)],
    body: { y: 0.025 * Math.abs(S(u * 6)) },
  }) },
  sleep: { amp: 1.0, pose: u => ({ Head: [0.1 * S(u * 1.2), 0, 0], body: {} }) },
  fly: { amp: 1.6, pose: u => ({
    Shoulder_L: [0.3, 0, 1.2], Shoulder_R: [0.3, 0, -1.2],
    body: { y: 0.35 + 0.08 * S(u * 3), lean: 0.3, side: 0.08 * S(u * 1.5) },
  }) },
};
// gestures that aim somewhere get mirrored toward the side Madzu faces
const AIMED = new Set(['hi', 'point', 'think', 'wink', 'talk']);
function mirror(P) {
  const out = {};
  for (const [n, v] of Object.entries(P)) {
    if (n === 'body') { out.body = Object.assign({}, v, { spin: -(v.spin || 0), side: -(v.side || 0) }); continue; }
    const m = n.endsWith('_L') ? n.slice(0, -2) + '_R' : n.endsWith('_R') ? n.slice(0, -2) + '_L' : n;
    out[m] = [v[0], -v[1], -v[2]];
  }
  return out;
}
ACTIONS.sit = { amp: ACTIONS.think.amp, pose: ACTIONS.think.pose };

const _e = new THREE.Euler(), _q = new THREE.Quaternion(), _id = new THREE.Quaternion(), _axis = new THREE.Vector3();

export function makePerformer(model, group) {
  const bones = {};
  model.traverse(o => { if (BODY.includes(o.name) && !bones[o.name]) bones[o.name] = o; });
  const halves = {};
  model.traverse(o => { const m = /^(.*)_half$/.exec(o.name || ''); if (m && bones[m[1]]) halves[m[1]] = o; });
  const rest = {}, restHalf = {};
  for (const [n, b] of Object.entries(bones)) rest[n] = b.quaternion.clone();
  for (const [n, h] of Object.entries(halves)) restHalf[n] = h.quaternion.clone();
  const restHipsY = bones.Hips ? bones.Hips.position.y : 0;
  // what we wrote last frame: a bone the clip does not animate still holds it, and
  // must start again from the bind pose (else the offsets pile up every frame)
  const wrote = {}; for (const n of Object.keys(bones)) wrote[n] = new THREE.Quaternion(NaN, 0, 0, 0);
  let wroteHipsY = NaN;
  const off = {}; for (const n of Object.keys(bones)) off[n] = [0, 0, 0];
  // per bone: 0 = offsets add to the clip, 1 = the hand-made pose replaces the clip
  // (gestures: the clip's own arm motion would fight the pose and hide the arm)
  const absW = {}; for (const n of Object.keys(bones)) absW[n] = 0;
  const _qa = new THREE.Quaternion();
  const body = { y: 0, spin: 0, lean: 0, side: 0, tx: 0 };
  let amp = 1, last = null, u = 0, ph = 0;

  return {
    ok: Object.keys(bones).length >= 10,
    // st: shown state, dt: seconds, restart: same action asked again, speed: walk speed factor
    apply(st, dt, restart, moving, face = 1) {
      const A = ACTIONS[st] || ACTIONS.idle;
      if (st !== last || restart) { u = 0; last = st; }
      u += dt;
      ph += dt * (st === 'run' ? 17 : 10.5) * (moving === false ? 0 : 1);
      const k = 1 - Math.exp(-dt * 14);
      amp += (A.amp - amp) * k;
      let P = A.pose(u, ph) || {};
      if (face < 0 && AIMED.has(st)) P = mirror(P);
      const B = P.body || {};
      for (const n of Object.keys(body)) body[n] += ((B[n] || 0) - body[n]) * (n === 'spin' ? Math.min(1, k * 2.5) : k);
      if (bones.Hips && bones.Hips.position.y === wroteHipsY) bones.Hips.position.y = restHipsY;
      for (const [n, b] of Object.entries(bones)) {
        if (b.quaternion.equals(wrote[n])) b.quaternion.copy(rest[n]);
        // 1) exaggerate the clip: scale this bone's rotation away from the bind pose
        if (amp !== 1) {
          _q.copy(rest[n]).invert().multiply(b.quaternion);          // delta = rest^-1 * clip
          if (_q.w < 0) { _q.x = -_q.x; _q.y = -_q.y; _q.z = -_q.z; _q.w = -_q.w; }
          const ang = 2 * Math.acos(Math.min(1, _q.w));
          if (ang > 1e-4) {
            _axis.set(_q.x, _q.y, _q.z).normalize();
            _q.setFromAxisAngle(_axis, Math.min(ang * amp, 2.6));
            b.quaternion.copy(rest[n]).multiply(_q);
          }
        }
        // 2) hand-made pose on top (smoothed so actions blend into each other)
        const t = P[n] || [0, 0, 0], o = off[n];
        o[0] += (t[0] - o[0]) * k; o[1] += (t[1] - o[1]) * k; o[2] += (t[2] - o[2]) * k;
        absW[n] += (((A.abs && P[n]) ? 1 : 0) - absW[n]) * k;
        _e.set(o[0], o[1], o[2]); _q.setFromEuler(_e);
        if (absW[n] > 0.001) { _qa.copy(rest[n]).multiply(_q); b.quaternion.multiply(_q).slerp(_qa, absW[n]); }
        else if (o[0] || o[1] || o[2]) b.quaternion.multiply(_q);
        // joint caps follow half the bone's rotation
        if (halves[n]) halves[n].quaternion.copy(_id).slerp(b.quaternion, 0.5);
        wrote[n].copy(b.quaternion);
      }
      if (bones.Hips && amp !== 1) bones.Hips.position.y = restHipsY + (bones.Hips.position.y - restHipsY) * Math.min(amp, 1.6);
      if (bones.Hips) wroteHipsY = bones.Hips.position.y;
      // 3) whole-body motion (model faces +X inside the pet root)
      group.position.set(body.tx, body.y, 0);
      group.rotation.set(body.side, body.spin, -body.lean);
    },
  };
}
