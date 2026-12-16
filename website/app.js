// Starfield
(() => {
  const c = document.getElementById('stars'), x = c.getContext('2d');
  let w, h, stars = [];
  const resize = () => {
    w = c.width = innerWidth * devicePixelRatio; h = c.height = innerHeight * devicePixelRatio;
    stars = Array.from({length: Math.min(260, (innerWidth * innerHeight) / 5000)}, () => ({
      x: Math.random() * w, y: Math.random() * h, z: Math.random() * 1.2 + .2, t: Math.random() * 6.28
    }));
  };
  resize(); addEventListener('resize', resize);
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  (function draw() {
    x.clearRect(0, 0, w, h);
    for (const s of stars) {
      s.t += .02; s.y -= s.z * .25 * devicePixelRatio; if (s.y < 0) s.y = h;
      const a = .35 + Math.sin(s.t) * .3;
      x.fillStyle = s.z > 1 ? `rgba(0,240,255,${a})` : s.z > .8 ? `rgba(255,43,214,${a * .8})` : `rgba(220,235,255,${a})`;
      x.fillRect(s.x, s.y, s.z * 1.6 * devicePixelRatio, s.z * 1.6 * devicePixelRatio);
    }
    if (!still) requestAnimationFrame(draw);
  })();
})();

// Hero tilt
const mon = document.querySelector('.tilt');
if (mon && matchMedia('(min-width:1001px)').matches) {
  addEventListener('mousemove', e => {
    const rx = (e.clientY / innerHeight - .5) * -8 + 6, ry = (e.clientX / innerWidth - .5) * 14 - 12;
    mon.style.transform = `rotateY(${ry}deg) rotateX(${rx}deg)`;
  });
}

// Reveal on scroll
const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), {threshold: .12});
document.querySelectorAll('.reveal').forEach((el, i) => { el.style.transitionDelay = (i % 4) * 70 + 'ms'; io.observe(el); });

// Terminal typing demo
const script = [
  ['p', 'madz ❯ '], ['t', 'oru flask todo app pannu, run pannu\n'],
  ['ai', 'madz ai › '], ['o', 'Sure! Creating a Flask todo app.\n'],
  ['d', '  + app.py            (42 lines)\n  + templates/index.html (31 lines)\n'],
  ['o', '  Run: '], ['c', 'pip install flask && python app.py'], ['o', '  [y/N] '], ['t', 'y\n'],
  ['ok', '  ✔ Running on http://127.0.0.1:5000\n\n'],
  ['p', 'madz ❯ '], ['t', 'find all pdf files bigger than 10mb\n'],
  ['ai', 'madz ai › '], ['c', 'find ~ -name "*.pdf" -size +10M\n'],
  ['ok', '  ✔ 3 files found\n\n'],
  ['p', 'madz ❯ '], ['t', 'en laptop ein slow ah iruku?\n'],
  ['ai', 'madz ai › '], ['o', 'Chrome is using 4.2 GB RAM in 38 tabs and your\n  disk is 94% full. Clean 6 GB of cache? [y/N]\n'],
];
const pre = document.getElementById('typer');
const cls = {p: 'p', ai: 'ai', ok: 'ok', d: 'dim', c: 'ok'};
let started = false;
async function type() {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  while (true) {
    pre.innerHTML = '';
    const cur = document.createElement('span'); cur.className = 'cur';
    for (const [k, txt] of script) {
      const span = document.createElement('span');
      if (cls[k]) span.className = cls[k];
      pre.appendChild(span); pre.appendChild(cur);
      const fast = k !== 't';
      for (const ch of txt) { span.textContent += ch; await sleep(fast ? 9 : 45 + Math.random() * 40); }
      await sleep(k === 't' ? 380 : 120);
    }
    await sleep(4500);
  }
}
new IntersectionObserver((es, o) => { if (es[0].isIntersecting && !started) { started = true; type(); o.disconnect(); } }).observe(pre);

// Screenshot gallery
const shots = [
  ['02-desktop', 'Desktop', 'Madz Glass desktop: macOS-style top bar + floating dock, welcome tour on first login.'],
  ['04-jarvis-hud', 'Jarvis', 'Madz AI HUD (Meta+J): ask anything, it knows your system.'],
  ['05-madz-ai-terminal', 'AI Terminal', 'Madz AI Terminal: talk, code, run. Tanglish works too.'],
  ['03-start-menu', 'Start menu', 'Start menu with categories, search and power.'],
  ['spot', 'Spotlight', 'Madz Spotlight (Meta+Space): apps, math and AI answers in one bar.'],
  ['06-file-manager', 'Files', 'File manager with glass theme.'],
  ['10-app-store', 'App Store', 'App store with Flathub built in.'],
  ['12-security-console', 'Security', 'Madz Security Console: describe a target, AI runs the right tool.'],
  ['11-security-tools', 'Security tools', '40+ professional security tools, one menu.'],
  ['13-wireshark', 'Wireshark', 'Wireshark ready out of the box.'],
  ['07-task-manager', 'Task manager', 'System monitor.'],
  ['08-office', 'Office', 'Full office suite included.'],
  ['09-calculator', 'Calculator', 'Everyday apps, modern look.'],
  ['01-boot-menu', 'Boot', 'Branded boot menu: live session or install.'],
].map(([f, t, d]) => ({src: `assets/shots/${f === 'spot' ? '03-spotlight-ai' : f}.webp`, t, d}));
const main = document.getElementById('shotMain'), cap = document.getElementById('shotCap');
const tabs = document.getElementById('shotTabs'), thumbs = document.getElementById('thumbs');
let idx = 0;
shots.forEach((s, i) => {
  const b = document.createElement('button'); b.textContent = s.t; b.onclick = () => show(i); tabs.appendChild(b);
  const im = document.createElement('img'); im.src = s.src; im.alt = s.t; im.onclick = () => show(i); thumbs.appendChild(im);
});
function show(i) {
  idx = (i + shots.length) % shots.length;
  main.style.opacity = 0;
  setTimeout(() => { main.src = shots[idx].src; main.alt = shots[idx].d; main.style.opacity = 1; }, 150);
  cap.innerHTML = `<b>${shots[idx].t}</b>${shots[idx].d}`;
  [...tabs.children].forEach((b, j) => b.classList.toggle('on', j === idx));
  [...thumbs.children].forEach((b, j) => b.classList.toggle('on', j === idx));
}
show(0);
document.querySelector('.prev').onclick = () => show(idx - 1);
document.querySelector('.next').onclick = () => show(idx + 1);
addEventListener('keydown', e => {
  if (!lb.hidden && e.key === 'Escape') lb.hidden = true;
  if (e.key === 'ArrowRight' && document.activeElement.closest?.('#screens')) show(idx + 1);
  if (e.key === 'ArrowLeft' && document.activeElement.closest?.('#screens')) show(idx - 1);
});
const lb = document.getElementById('lightbox');
document.querySelector('.frame').onclick = () => { lb.querySelector('img').src = main.src; lb.hidden = false; };
lb.onclick = () => lb.hidden = true;

// Mobile menu
{
  const bt = document.querySelector('.burger'), mn = document.getElementById('mnav');
  const set = open => { mn.hidden = !open; bt.setAttribute('aria-expanded', open); bt.setAttribute('aria-label', open ? 'Close menu' : 'Open menu'); };
  bt.onclick = e => { e.stopPropagation(); set(mn.hidden); };
  mn.querySelectorAll('a').forEach(a => a.addEventListener('click', () => set(false)));
  document.addEventListener('click', e => { if (!mn.hidden && !mn.contains(e.target)) set(false); });
  addEventListener('resize', () => { if (innerWidth > 860) set(false); });
}

// Swipe the screenshot viewer on touch screens
{
  const fr = document.querySelector('.frame');
  let sx = 0, sy = 0, moved = false;
  fr.addEventListener('touchstart', e => { sx = e.touches[0].clientX; sy = e.touches[0].clientY; moved = false; }, {passive: true});
  fr.addEventListener('touchend', e => {
    const dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy;
    if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) { moved = true; show(idx + (dx < 0 ? 1 : -1)); }
  });
  fr.addEventListener('click', e => { if (moved) { e.stopImmediatePropagation(); moved = false; } }, true);
}
// keep the active tab and thumb in view
const _show = show;
const centerIn = (box, el) => box.scrollTo({left: el.offsetLeft - box.offsetLeft - (box.clientWidth - el.offsetWidth) / 2, behavior: 'smooth'});
show = i => { _show(i); centerIn(tabs, tabs.children[idx]); centerIn(thumbs, thumbs.children[idx]); };
