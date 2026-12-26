// The solid stage: things made of simple solid shapes, shaded in flat steps with pencil lines in the shadows and an ink line around everything.
// Lengths are metres, y is up, the floor is y=0, and whoever stands there looks at +z, where the camera is.
const TAU_ = Math.PI * 2, clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), ease = x => { x = clamp(x); return x * x * (3 - 2 * x); }, mix = (a, b, k) => a + (b - a) * k;
const seeded = (s = 7) => () => (s = s * 16807 % 2147483647) / 2147483647;
const TOON = (() => {
  const W = 1080, H = 1920, steps = new THREE.DataTexture(new Uint8Array([118, 118, 212, 255, 255]), 5, 1, THREE.RedFormat);
  steps.minFilter = steps.magFilter = THREE.NearestFilter; steps.needsUpdate = true;
  let gl, colour, normals, quad, quadCam, quadScene, scale = 1, count = 1;
  const mats = new Map(), lines = new Map(), T = {W, H};
  T.mat = (color, o = {}) => {
    const key = o.map ? null : color + JSON.stringify(o);
    if (key && mats.has(key)) return mats.get(key);
    const m = new THREE.MeshToonMaterial({color, gradientMap: steps, side: o.both ? THREE.DoubleSide : THREE.FrontSide, transparent: !!o.see, opacity: o.see || 1, map: o.map || null,
      alphaTest: o.cut ? .5 : 0, emissive: o.glow || 0, emissiveIntensity: o.glow ? .8 : 0});
    m.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <opaque_fragment>', `
      float lit = dot(reflectedLight.directDiffuse, vec3(1.)) / max(dot(diffuseColor.rgb, vec3(1.)), .02) * 3.1416;
      vec2 at = gl_FragCoord.xy / ${scale.toFixed(3)};
      if (lit < 1.4) outgoingLight *= vec3(.9, .88, 1.06) * mix(1., .92, smoothstep(.5, .8, sin((at.x + at.y * .55 + sin(at.y * .02) * 6.) * .5)));  // Shadows are a little blue, never grey.
      ${o.map || o.see ? '' : `vec3 eye = normalize(vViewPosition);  // Round things catch the light: a bright edge towards the sky, and a small shine.
      outgoingLight += diffuseColor.rgb * smoothstep(.58, .74, 1. - abs(dot(normal, eye))) * smoothstep(-.1, .7, normal.y + normal.x * .4) * .3;
      #if NUM_DIR_LIGHTS > 0
        outgoingLight += smoothstep(.972, .982, dot(normal, normalize(directionalLights[0].direction + eye))) * step(1.4, lit) * .16;
      #endif`}
      #include <opaque_fragment>`); };
    if (key) mats.set(key, m);
    return m;
  };
  // Which way a surface looks, how far it is and which part it belongs to: where one of them jumps, there is an ink line.
  const lineMat = (id, map) => {
    const key = map ? map.uuid : id;
    if (!lines.has(key)) lines.set(key, new THREE.ShaderMaterial({side: THREE.DoubleSide, uniforms: {id: {value: id / 32}, map: {value: map || null}, cut: {value: map ? 1 : 0}},
      vertexShader: 'varying vec3 n; varying float d; varying vec2 u; void main(){ u = uv; n = normalMatrix * normal; vec4 p = modelViewMatrix * vec4(position, 1.); d = -p.z; gl_Position = projectionMatrix * p; }',
      fragmentShader: 'varying vec3 n; varying float d; varying vec2 u; uniform float id, cut; uniform sampler2D map; void main(){ if (cut > .5 && texture2D(map, u).a < .5) discard; vec3 q = normalize(n) * (gl_FrontFacing ? 1. : -1.); gl_FragColor = vec4(q.xy * .5 + .5, d, id); }'}));
    return lines.get(key);
  };
  T.start = canvas => {
    gl = new THREE.WebGLRenderer({canvas, antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance'});
    const info = gl.getContext().getExtension('WEBGL_debug_renderer_info');
    T.slow = /swiftshader|llvmpipe|software|basic render/i.test(info ? gl.getContext().getParameter(info.UNMASKED_RENDERER_WEBGL) : '');
    scale = T.slow ? .667 : 1; gl.setPixelRatio(1); gl.setSize(Math.round(W * scale), Math.round(H * scale), false);
    gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFShadowMap;
    const w = Math.round(W * scale), h = Math.round(H * scale);
    colour = new THREE.WebGLRenderTarget(w, h, {samples: 4, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter}); colour.texture.colorSpace = THREE.SRGBColorSpace;
    normals = new THREE.WebGLRenderTarget(w, h, {type: THREE.HalfFloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter});
    quadCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1); quadScene = new THREE.Scene();
    quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({uniforms: {c: {value: colour.texture}, n: {value: normals.texture}, px: {value: new THREE.Vector2(1 / w, 1 / h)}, s: {value: scale}, far: {value: 6}, pairs: {value: T.slow ? 6 : 10}},
      vertexShader: 'varying vec2 u; void main(){ u = uv; gl_Position = vec4(position.xy, 0., 1.); }',
      fragmentShader: `varying vec2 u; uniform sampler2D c, n; uniform vec2 px; uniform float s, far; uniform int pairs;
        float h(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
        float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
        float deep(vec2 p){ float z = texture2D(n, p).z; return z < .01 ? 60. : z; }
        void main(){
          vec2 q = u + (vec2(vn(u * vec2(50., 89.)), vn(u * vec2(50., 89.) + 9.)) - .5) * px * 3.4 * s;  // A hand is never quite steady.
          vec4 a = texture2D(n, q); float e = 0.;
          for (int i = 0; i < 16; i++) { float w = float(i) * .7854, r = i < 8 ? 1.3 : 2.5; vec4 b = texture2D(n, q + vec2(cos(w), sin(w)) * px * r * s);
            float near = min(a.z, b.z); near = near < .01 ? max(a.z, b.z) : near;
            float k = max(max(step(.004, abs(a.w - b.w)), smoothstep(.05, .09, abs(a.z - b.z) / max(near, .01))), .8 * smoothstep(.5, .75, length(a.xy - b.xy)));
            e += k * (i < 8 ? .3 : .09); }
          float z = deep(u), away = smoothstep(far * 1.35, far * 3.2, z), dark = 0.;
          // Where something touches the floor or a corner folds in, less light gets there. On a flat surface 1/depth is straight, so both sides cancel out.
          if (z < 59.) for (int i = 0; i < pairs; i++) { float w = float(i) * 2.4 + h(gl_FragCoord.xy) * .9, r = .34 * sqrt((float(i) + .6) / float(pairs)) / z * 1.54; vec2 o = vec2(cos(w) * px.x / px.y, sin(w)) * r;
            float l = z * z * (1. / deep(u + o) - 1. / z), m = z * z * (1. / deep(u - o) - 1. / z); // Something far in front only hides it.
            dark += smoothstep(.02, .24, l + m) * (1. - smoothstep(.22, .5, max(abs(l), abs(m)))) / float(pairs); }
          vec3 col = texture2D(c, u).rgb;
          // What is far behind is out of focus, as in a film, so one looks at what matters.
          if (away > .02) { vec3 soft = vec3(0.); float all = 0.; for (int i = 0; i < 12; i++) { float w = float(i) * 2.4, r = sqrt((float(i) + .5) / 12.) * 11. * away * s; vec2 o = u + vec2(cos(w), sin(w)) * px * r;
              float k = deep(o) < z * .72 ? .02 : 1.; soft += textureLod(c, o, away * 2.2).rgb * k; all += k; } col = soft / all; }
          col *= mix(vec3(1.), vec3(.42, .36, .56), dark * .85 * (1. - away));
          col = mix(col, vec3(.02, .016, .025), min(1., e) * .93 * (1. - away * .8));
          vec3 glow = (textureLod(c, u, 4.).rgb + textureLod(c, u + px * 24. * s, 5.).rgb + textureLod(c, u - px * 24. * s, 5.).rgb + textureLod(c, u, 6.).rgb) * .25;
          col += max(glow - .55, 0.) * .16;  // Bright things shine a little into what is around them.
          float light = dot(col, vec3(.3, .59, .11)); col = mix(vec3(light), col, 1.1);
          col *= mix(vec3(.94, .93, 1.08), vec3(1.05, 1.01, .94), smoothstep(.04, .6, light)); col = mix(col, col * col * (3. - 2. * col), .22);
          vec2 v = (u - vec2(.5, .52)) * vec2(.95, 1.); col *= 1. - .36 * smoothstep(.34, .84, length(v)); col *= .985 + .03 * vn(u * vec2(540., 960.));
          gl_FragColor = vec4(max(col, 0.), 1.);
          #include <colorspace_fragment>
        }`})); quadScene.add(quad);
  };
  T.scene = ({sky = ['#6fb4ff', '#d9eeff'], light = [4, 9, 6], night = false, wide = 7} = {}) => {
    const s = T.world = new THREE.Scene(), cv = document.createElement('canvas'), g = (cv.width = 4, cv.height = 256, cv.getContext('2d')), gr = g.createLinearGradient(0, 0, 0, 256);
    gr.addColorStop(0, sky[0]); gr.addColorStop(1, sky[1]); g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
    s.background = new THREE.CanvasTexture(cv); s.background.colorSpace = THREE.SRGBColorSpace;
    s.add(new THREE.HemisphereLight(night ? 0x9db0ff : 0xffffff, night ? 0x3a3560 : 0xcfc4d8, night ? .85 : 1.5));
    const sun = new THREE.DirectionalLight(night ? 0xa9bcff : 0xfff2dc, night ? 1.1 : 2.1); sun.position.set(...light); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -.0006; sun.shadow.normalBias = .02;
    Object.assign(sun.shadow.camera, {left: -wide, right: wide, top: wide, bottom: -wide, near: .5, far: 40}); s.add(sun, sun.target);
    T.cam = new THREE.PerspectiveCamera(36, W / H, .1, 90); return s;
  };
  T.clear = () => { if (T.world) T.world.traverse(m => { if (m.isMesh) m.geometry.dispose(); }); T.world = null; };
  T.draw = () => {
    const s = T.world, bg = s.background, kept = [];
    gl.setRenderTarget(colour); gl.render(s, T.cam);
    s.background = null; s.traverse(m => { if (m.isMesh) { kept.push([m, m.material, m.layers.mask]); if (m.userData.noline || m.material.transparent) m.layers.mask = 0; else m.material = lineMat(m.userData.id, m.material.alphaTest ? m.material.map : null); } });
    gl.shadowMap.autoUpdate = false; gl.setRenderTarget(normals); gl.setClearColor(0, 0); gl.clear(); gl.render(s, T.cam); gl.shadowMap.autoUpdate = true;
    for (const [m, a, l] of kept) { m.material = a; m.layers.mask = l; }
    s.background = bg; quad.material.uniforms.far.value = T.focus || 6; gl.setRenderTarget(null); gl.render(quadScene, quadCam);
  };
  T.id = () => (count = count % 250 + 1);
  T.mesh = (geo, color, o = {}) => { const m = new THREE.Mesh(geo, color.isMaterial ? color : T.mat(color, {both: o.both, see: o.see, glow: o.glow})); m.castShadow = !o.see && !o.light; m.receiveShadow = !o.light; m.userData = {id: o.id || T.id(), noline: o.noline};
    if (o.at) m.position.set(...o.at); if (o.turn) m.rotation.set(...o.turn); if (o.size) m.scale.set(...o.size); return m; };
  return T;
})();
const {mesh} = TOON, group = (...kids) => { const g = new THREE.Group(); for (const k of kids.flat()) if (k) g.add(k); return g; }, at = (g, x, y, z, turn = 0, size = 1) => { g.position.set(x, y, z); g.rotation.y = turn; g.scale.setScalar(size); return g; };
const box = (w, h, d, c, o = {}) => mesh(new THREE.RoundedBoxGeometry(w, h, d, 2, o.r ?? Math.min(w, h, d) * .12), c, o), ball = (r, c, o = {}) => mesh(new THREE.SphereGeometry(r, 28, 20), c, o),
  can = (a, b, h, c, o = {}) => mesh(new THREE.CylinderGeometry(a, b, h, 32, 1, !!o.open), c, o), cone = (r, h, c, o = {}) => mesh(new THREE.ConeGeometry(r, h, o.n || 20), c, o),
  pill = (r, h, c, o = {}) => mesh(new THREE.CapsuleGeometry(r, h, 6, 16), c, o), lathe = (p, c, o = {}) => mesh(new THREE.LatheGeometry(p.map(q => new THREE.Vector2(...q)), 36), c, o),
  tube = (p, r, c, o = {}) => mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(p.map(q => new THREE.Vector3(...q))), 28, r, 12), c, o), ring = (r, w, c, o = {}) => mesh(new THREE.TorusGeometry(r, w, 10, 32, o.arc || TAU_), c, o);

// A pattern that is painted on a surface: draw(g, w, random).
function painted(color, draw, times = [1, 1], size = 512) {
  const cv = document.createElement('canvas'); cv.width = cv.height = size; const g = cv.getContext('2d'); g.fillStyle = color; g.fillRect(0, 0, size, size); draw(g, size, seeded(11));
  const t = new THREE.CanvasTexture(cv); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...times); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return TOON.mat('#ffffff', {map: t});
}
const planks = (color, dark, times, n = 8) => painted(color, (g, w, r) => { for (let i = 0; i < n; i++) { const y = i * w / n; g.fillStyle = `rgba(90,40,0,${.02 + r() * .1})`; g.fillRect(0, y, w, w / n); g.strokeStyle = dark; g.lineWidth = 3; g.strokeRect(-9, y, w + 18, w / n);
  const x = r() * w; g.beginPath(); g.moveTo(x, y); g.lineTo(x, y + w / n); g.stroke(); g.lineWidth = 1.2; for (let k = 0; k < 4; k++) { const b = y + (k + .7) * w / n / 5, a = r() * w; g.beginPath(); g.moveTo(a, b); g.bezierCurveTo(a + 60, b - 4, a + 90, b + 5, a + 100 + r() * 90, b); g.stroke(); } } }, times);
const tiles = (color, dark, times, n = 4) => painted(color, (g, w) => { g.strokeStyle = dark; g.lineWidth = 5; for (let i = 0; i <= n; i++) { g.beginPath(); g.moveTo(i * w / n, 0); g.lineTo(i * w / n, w); g.moveTo(0, i * w / n); g.lineTo(w, i * w / n); g.stroke(); } }, times);
const meadow = (color, dark, times = [8, 8]) => painted(color, (g, w, r) => { g.strokeStyle = dark; g.lineWidth = 2.4; for (let i = 0; i < 70; i++) { const x = r() * w, y = r() * w; g.beginPath(); g.moveTo(x, y); g.lineTo(x - 5, y - 12); g.moveTo(x, y); g.lineTo(x + 4, y - 14); g.stroke(); } }, times);

// ---- people ----
const FEELS = {happy: {brow: -.25, mouth: 'smile'}, scared: {brow: -.55, up: .03, eye: 1.25, dot: .7, mouth: 'scream', sweat: 1}, angry: {brow: .5, up: -.03, mouth: 'grit'}, sad: {brow: -.6, lid: .35, mouth: 'down', tear: 1},
  surprised: {brow: -.3, up: .06, eye: 1.3, dot: .75, mouth: 'o'}, tired: {brow: -.2, lid: .6, mouth: 'flat'}, disgusted: {brow: .3, lid: .4, mouth: 'down', skin: 1}, proud: {brow: .15, lid: .25, mouth: 'smile'},
  embarrassed: {brow: -.5, mouth: 'flat', blush: 1}, calm: {brow: -.1, mouth: 'smile'}, asleep: {brow: -.2, lid: 1, mouth: 'smile'}};
const LOOK_OF = {you: {shirt: '#ff8038', pants: '#34507f', hair: '#5b3420', wear: 'hoodie', shoe: '#f6f3ea'}, mom: {shirt: '#e8737a', pants: '#4a4f7a', hair: '#7a3b22', style: 'long', wear: 'dots', lash: 1}, dad: {shirt: '#4f8a5b', pants: '#5a4a3c', hair: '#2e2320', beard: 1, skin: '#e8a77c', wear: 'check', shoe: '#7a4a2c'},
  grandma: {shirt: '#a88bd0', pants: '#6a5a86', hair: '#d9d9e0', style: 'bun', glasses: 1, wear: 'cardigan', lash: 1, shoe: '#5b4a78'}, kid: {shirt: '#ffd23f', pants: '#3f7fd0', hair: '#b5652b', tall: .72, wear: 'stripes'}, friend: {shirt: '#3aa7a0', pants: '#39404f', hair: '#2a2024', skin: '#9a6242', wear: 'band', style: 'curls', shoe: '#ffd23f'},
  boss: {shirt: '#39404f', pants: '#2c313d', hair: '#6d6a70', tie: 1, shoe: '#2a2024'}, farmer: {shirt: '#d9573f', pants: '#41639c', hair: '#a86a35', hat: 'straw', bib: 1, wear: 'check', shoe: '#6a4a30'}, worker: {shirt: '#ff9d2e', pants: '#4a5468', hair: '#3a2820', hat: 'helmet', skin: '#c98a5e', wear: 'vest', shoe: '#b98a4a'},
  scientist: {shirt: '#fbfdff', pants: '#5b6b80', hair: '#2b2430', glasses: 1, coat: 1, skin: '#d99b74'}, cook: {shirt: '#ffffff', pants: '#454b57', hair: '#4b2f22', hat: 'cook', wear: 'buttons', shoe: '#2a2024'}, king: {shirt: '#a63048', pants: '#6a2338', hair: '#8a5a2c', hat: 'crown', beard: 1, wear: 'buttons', shoe: '#ffcf2e'}};
// The pattern of a shirt.
const CLOTH = {stripes: c => painted(c, (g, w) => { g.fillStyle = '#ff7a3a'; for (let i = 0; i < 4; i++) g.fillRect(0, (i + .3) * w / 4, w, w / 11); }), dots: c => painted(c, (g, w) => { g.fillStyle = '#fff3e8'; for (let i = 0; i < 40; i++) { g.beginPath(); g.arc((i % 5 + (i / 5 | 0) % 2 * .5 + .25) * w / 5, ((i / 5 | 0) + .5) * w / 8, w / 38, 0, TAU_); g.fill(); } }, [3, 1]),
  check: c => painted(c, (g, w) => { for (let i = 0; i < 4; i++) { g.fillStyle = '#1a1c3044'; g.fillRect(i * w / 4, 0, w / 8, w); g.fillRect(0, i * w / 4, w, w / 8); g.fillStyle = '#fff3d066'; g.fillRect((i + .72) * w / 4, 0, w / 60, w); g.fillRect(0, (i + .72) * w / 4, w, w / 60); } }, [2, 1.4]), band: c => painted(c, (g, w) => { g.fillStyle = '#fff3e0'; g.fillRect(0, w * .4, w, w * .16); g.fillStyle = '#ffb52e'; g.fillRect(0, w * .45, w, w * .06); })};
function person(who) {
  const q = LOOK_OF[who] || LOOK_OF.you, skin = q.skin || '#f2b98f', hair = q.hair, p = group(), hips = group(), chest = group(), head = group(), I = {skin: 251, shirt: 252, pants: 253, hair: 254};
  hips.position.y = .82; p.add(hips); chest.position.y = .02; hips.add(lathe([[0, -.12], [.19, -.12], [.23, 0], [.2, .1], [0, .1]], q.pants, {id: I.pants, size: [1, 1, .78]}), chest);
  chest.add(lathe([[0, 0], [.21, 0], [.235, .12], [.25, .34], [.2, .48], [.08, .55], [0, .55]], CLOTH[q.wear] ? CLOTH[q.wear](q.shirt) : q.shirt, {id: I.shirt, size: [1, 1, .74]}), can(.07, .08, .14, skin, {id: I.skin, at: [0, .58, 0]}), head); head.position.y = .62;
  const parts = {q, skins: []}, S = (m) => { parts.skins.push(m); return m; };
  head.add(S(ball(.3, skin, {id: I.skin, at: [0, .27, 0], size: [1, 1.05, .94]})), S(ball(.034, skin, {at: [0, .215, .287]})));
  parts.eyes = [-1, 1].map(s => { const e = group(ball(.085, '#ffffff', {id: 240, size: [.86, 1.15, .5]})), d = group(ball(.043, '#241a1a', {id: 241, size: [1, 1.2, .5]}), ball(.013, '#ffffff', {id: 242, noline: 1, at: [.016, .024, .024]})), lid = mesh(new THREE.SphereGeometry(.093, 20, 12, 0, TAU_, 0, 1.57), skin, {id: 243, size: [.9, 1.2, .56]});
    e.position.set(s * .115, .29, .235); d.position.set(-s * .008, -.005, .037); e.add(d, lid); e.dot = d; e.lid = lid; head.add(e, S(ball(.07, skin, {at: [s * .295, .24, 0], size: [.6, 1, .8]}))); return e; });
  parts.brows = [-1, 1].map(s => { const b = pill(.016, .09, hair, {id: 244, at: [s * .12, .44, .284]}); head.add(b); return b; });
  const mouths = parts.mouths = {smile: mesh(new THREE.CircleGeometry(.065, 24, Math.PI, Math.PI), '#7a2430', {both: 1}), o: mesh(new THREE.CircleGeometry(.04, 20), '#7a2430', {both: 1, size: [1, 1.25, 1]}), scream: mesh(new THREE.CircleGeometry(.075, 24), '#7a2430', {both: 1, size: [1, 1.15, 1]}),
    flat: pill(.009, .08, '#4a2020', {turn: [0, 0, 1.57]}), down: ring(.05, .009, '#4a2020', {arc: Math.PI}), grit: box(.13, .055, .02, '#ffffff', {r: .008})};
  mouths.smile = group(mouths.smile, mesh(new THREE.CircleGeometry(.03, 16), '#f0707a', {both: 1, id: 239, at: [0, -.042, .003], size: [1, .6, 1]}), box(.085, .016, .006, '#ffffff', {id: 238, at: [0, -.011, .004], r: .003})); mouths.scream = group(mouths.scream, mesh(new THREE.CircleGeometry(.042, 18), '#f0707a', {both: 1, id: 239, at: [0, -.045, .003], size: [1, .62, 1]}), box(.08, .02, .006, '#ffffff', {id: 238, at: [0, .06, .004], r: .004}));
  for (const [k, m] of Object.entries(mouths)) { m.position.set(0, k == 'down' ? .125 : k == 'smile' ? .165 : k == 'scream' ? .1 : .145, k == 'scream' ? .282 : .29); m.rotation.x = .16; head.add(m); }
  for (const s of [-1, 1]) for (const k of ['tear', 'blush']) { const m = k == 'tear' ? ball(.026, '#7fd0ff', {at: [s * .13, .17, .275], size: [1, 1.5, 1]}) : mesh(new THREE.CircleGeometry(.045, 16), '#f0826f', {noline: 1, at: [s * .19, .19, .245], turn: [0, s * .75, 0]}); (parts[k] ||= []).push(m); head.add(m); }
  for (const s of [-1, 1]) { head.add(mesh(new THREE.CircleGeometry(.04, 18), '#' + new THREE.Color(skin).lerp(new THREE.Color('#ff5a4a'), .32).getHexString(), {noline: 1, at: [s * .185, .185, .248], turn: [0, s * .72, 0], size: [1.15, .8, 1]})); if (q.lash) for (let i = 0; i < 3; i++) head.add(pill(.007, .035, '#241a1a', {at: [s * (.15 + i * .022), .372 - i * .016, .268 - i * .014], turn: [0, 0, -s * (.45 + i * .35)]})); }
  parts.sweat = ball(.03, '#8fd8ff', {at: [.24, .43, .19], size: [1, 1.6, 1]}); head.add(parts.sweat);
  head.add(mesh(new THREE.SphereGeometry(.325, 30, 18, 0, TAU_, 0, 1.5), hair, {id: I.hair, at: [0, .29, -.035], turn: [-.42, 0, 0], both: 1}));
  if (q.style == 'curls') for (let i = 0; i < 34; i++) { const a = i * 2.4, u = 1 - i / 42; head.add(ball(.085, hair, {id: 200 + i % 7, at: [Math.sin(a) * Math.sqrt(1 - u * u) * .3, .32 + u * .29, Math.cos(a) * Math.sqrt(1 - u * u) * .29 - .05]})); }
  else if (!q.hat || q.hat == 'crown') { for (let i = 0; i < 6; i++) head.add(cone(.09, .2, hair, {id: 210 + i % 2, at: [-.21 + i * .084, .55 - Math.abs(i - 2.5) * .028, .16], turn: [1.95, 0, .55 - i * .22]}));  // The fringe, and tufts that stand up.
    if (!q.style && !q.hat) for (const [x, y, z, a, b] of [[-.1, .635, -.02, -.35, .35], [.03, .66, -.03, -.3, -.05], [.14, .62, -.04, -.4, -.45], [0, .6, -.2, -1.0, .1]]) head.add(cone(.07, .17, hair, {id: I.hair, at: [x, y, z], turn: [a, 0, b]})); }
  if (q.style == 'long') head.add(...[-1, 1].map(s => pill(.075, .34, hair, {id: I.hair, at: [s * .285, .16, .04], turn: [0, 0, s * .06]})), lathe([[0, .1], [.3, .05], [.33, -.25], [.26, -.42], [0, -.42]], hair, {id: I.hair, at: [0, .3, -.1], size: [1, 1, .75]}));
  if (q.style == 'bun') head.add(ball(.14, hair, {id: I.hair, at: [0, .62, -.1]}));
  if (q.beard) head.add(mesh(new THREE.SphereGeometry(.31, 24, 14, 0, TAU_, 2.0, 1.2), hair, {id: I.hair, at: [0, .27, .01], turn: [.12, 0, 0]}));
  if (q.glasses) for (const s of [-1, 1]) head.add(ring(.1, .012, '#2c2a33', {at: [s * .118, .29, .29]}));
  if (q.hat == 'straw') head.add(can(.5, .52, .03, '#e8c25a', {at: [0, .47, -.03], turn: [-.1, 0, 0]}), lathe([[0, .22], [.2, .2], [.27, .02], [.27, 0], [0, 0]], '#e8c25a', {at: [0, .48, -.03], turn: [-.1, 0, 0]}), can(.275, .28, .05, '#b5432e', {at: [0, .51, -.03], turn: [-.1, 0, 0]}));
  if (q.hat == 'helmet') head.add(mesh(new THREE.SphereGeometry(.36, 28, 14, 0, TAU_, 0, 1.5), '#ffcf2e', {at: [0, .34, -.02], turn: [-.12, 0, 0], both: 1}), can(.4, .41, .03, '#ffcf2e', {at: [0, .37, .03]}));
  if (q.hat == 'cook') head.add(can(.25, .26, .16, '#ffffff', {at: [0, .58, -.03]}), ball(.3, '#ffffff', {at: [0, .74, -.03], size: [1, .62, 1]}));
  if (q.hat == 'crown') { head.add(can(.27, .26, .1, '#ffcf2e', {at: [0, .56, -.02], open: 1, both: 1})); for (let i = 0; i < 8; i++) head.add(cone(.06, .13, '#ffcf2e', {at: [Math.sin(i * .785) * .26, .66, Math.cos(i * .785) * .26 - .02]})); }
  const dark = '#' + new THREE.Color(q.shirt).multiplyScalar(.62).getHexString(), front = (y, z = 0) => .74 * (y < .34 ? mix(.235, .25, (y - .12) / .22) : mix(.25, .2, (y - .34) / .14)) + z, button = y => ball(.017, '#fff3d8', {at: [0, y, front(y, .004)], size: [1, 1, .6]});
  hips.add(can(.226, .226, .045, q.belt || '#4a3226', {at: [0, .035, 0], size: [1, 1, .79]}), box(.07, .055, .02, '#ffcf4a', {at: [0, .035, .182], r: .012}));
  if (q.wear == 'hoodie') chest.add(ring(.125, .052, q.shirt, {id: I.shirt, at: [0, .53, -.03], turn: [1.25, 0, 0], size: [1.15, 1, 1.1]}), ball(.13, q.shirt, {id: I.shirt, at: [0, .47, -.17], size: [1.2, .95, .7]}), box(.25, .13, .03, dark, {at: [0, .14, front(.14, .002)], turn: [-.05, 0, 0], r: .03}),
    ...[-1, 1].map(s => tube([[s * .05, .5, .125], [s * .055, .42, front(.42, .014)], [s * .05, .33, front(.33, .012)]], .009, '#fff6e8')), can(.232, .222, .05, dark, {at: [0, .035, 0], size: [1, 1, .77]}));
  if (q.wear == 'cardigan') chest.add(box(.075, .46, .02, '#f7ead6', {at: [0, .25, front(.25, .004)], r: .01}), ...[.12, .24, .36].map(y => ball(.016, '#ffcf4a', {at: [.055, y, front(y, .012)]})), ...Array.from({length: 9}, (_, i) => ball(.02, '#fff8ee', {at: [Math.sin((i - 4) * .3) * .13, .48 - Math.cos((i - 4) * .3) * .035, front(.45, .016) - Math.abs(i - 4) * .012]})));
  if (q.wear == 'vest') chest.add(...[-1, 1].map(s => box(.05, .5, .02, '#f4ff5a', {at: [s * .12, .26, front(.26, -.012)], turn: [0, s * .5, 0], r: .008})), can(.251, .251, .05, '#f4ff5a', {at: [0, .2, 0], size: [1, 1, .75]}));
  if (q.wear == 'buttons') chest.add(...[.1, .2, .3, .4].map(button)); if (q.coat) chest.add(...[.12, .24].map(button), ...[-1, 1].map(s => box(.05, .24, .014, '#e3e9f2', {at: [s * .06, .4, front(.4, .002)], turn: [-.14, s * .2, s * .28], r: .006})), box(.09, .09, .016, '#e3e9f2', {at: [.12, .3, front(.3, -.018)], turn: [0, .45, 0], r: .008}), pill(.008, .06, '#3f7fd0', {at: [.12, .355, front(.35, -.008)]}));
  if (['dots', 'check', 'stripes', 'band'].includes(q.wear)) chest.add(ring(.098, .021, q.wear == 'check' ? q.shirt : '#fff3e8', {at: [0, .525, 0], turn: [1.5, 0, 0], size: [1.1, .95, 1]}));
  if (q.tie) chest.add(...[-1, 1].map(s => box(.1, .05, .016, '#ffffff', {at: [s * .05, .5, .125], turn: [-.5, 0, s * -.5], r: .006})), mesh(new THREE.ConeGeometry(.045, .28, 4), '#d8392b', {at: [0, .3, .2], size: [1, 1, .4]}));
  if (q.bib) chest.add(box(.26, .24, .03, q.pants, {id: I.pants, at: [0, .16, .178]}), ...[-1, 1].map(s => box(.05, .24, .03, q.pants, {id: I.pants, at: [s * .1, .36, .165], turn: [-.2, 0, 0]})));
  if (q.coat) hips.add(lathe([[.24, .1], [.29, -.3]], q.shirt, {id: I.shirt, both: 1, size: [1, 1, .8]}));
  const limb = (r1, r2, a, b, up, low, i, j) => { const g = group(), k = group(pill(r2, b - r2, low, {id: j, at: [0, -b / 2, 0]})); g.add(pill(r1, a - r1, up, {id: i, at: [0, -a / 2, 0]}), k); k.position.y = -a; g.k = k; g.a = a; g.b = b; return g; };
  p.arms = [-1, 1].map(s => { const g = limb(.068, .055, .31, .29, q.shirt, q.coat || q.tie || q.wear == 'hoodie' ? q.shirt : skin, 245, 246), h = group(ball(.078, skin, {id: 247}), pill(.024, .05, skin, {id: 247, at: [-s * .06, .01, .04], turn: [.5, 0, s * .7]})); h.position.y = -.33; g.k.add(h, can(.066, .064, .035, q.wear == 'hoodie' ? dark : '#fff3e8', {at: [0, q.wear == 'hoodie' || q.coat || q.tie ? -.27 : -.02, 0]})); g.hand = h; g.position.set(s * .25, .44, 0); g.side = s; chest.add(g); return g; });
  p.legs = [-1, 1].map(s => { const g = limb(.092, .078, .38, .36, q.pants, q.pants, 248, 248); g.k.add(box(.17, .12, .3, q.shoe || '#e0402e', {at: [0, -.37, .05], r: .05}), box(.182, .045, .315, q.shoe == '#f6f3ea' ? '#ff8038' : '#ffffff', {at: [0, -.42, .05], r: .015}), can(.09, .092, .05, q.pants, {at: [0, -.3, 0]}), ...[.06, .1].map(z => pill(.009, .07, q.shoe == '#f6f3ea' ? '#ff8038' : '#fff6e8', {at: [0, -.305 - (z - .06) * .35, z + .02], turn: [0, 0, 1.57]}))); g.position.set(s * .11, -.02, 0); hips.add(g); return g; });
  p.scale.setScalar(q.tall || 1);
  p.reach = (i, x, y, z) => { // Puts a hand where it should be, with the elbow down and outwards: in the space of the chest.
    const g = p.arms[i], a = g.a, b = g.b + .04, v = new THREE.Vector3(x, y, z).sub(g.position), d = clamp(v.length(), .08, a + b - .002), dir = v.normalize(), pole = new THREE.Vector3(g.side * .5, -1, -.35), A = Math.acos(clamp((a * a + d * d - b * b) / (2 * a * d), -1, 1));
    pole.addScaledVector(dir, -pole.dot(dir)).normalize(); const u = dir.clone().multiplyScalar(Math.cos(A)).addScaledVector(pole, Math.sin(A)), l = dir.clone().multiplyScalar(d).addScaledVector(u, -a).normalize(), down = new THREE.Vector3(0, -1, 0);
    g.quaternion.setFromUnitVectors(down, u.normalize()); g.k.quaternion.copy(g.quaternion).invert().multiply(new THREE.Quaternion().setFromUnitVectors(down, l)); };
  p.face = (feels, T, look = [0, 0]) => { const f = FEELS[feels] || FEELS.calm, blink = (T * .37 + .3) % 1 < .035 ? 1 : 0;
    parts.eyes.forEach((e, i) => { e.scale.setScalar(f.eye || 1); e.dot.scale.setScalar(f.dot || 1); e.dot.position.x = (i ? -.008 : .008) + look[0] * .03; e.dot.position.y = -.005 + look[1] * .035; const shut = Math.max(blink, f.lid || 0); e.lid.visible = shut > 0; e.lid.rotation.x = -.75 + shut * 1.75; });
    parts.brows.forEach((b, i) => { const s = i ? 1 : -1; b.position.y = .44 + (f.up || 0); b.rotation.set(0, 0, Math.PI / 2 + s * (f.brow || 0)); });
    for (const [k, m] of Object.entries(parts.mouths)) m.visible = k == f.mouth; parts.tear.forEach((m, i) => { m.visible = !!f.tear; m.position.y = .2 - (T * .6 + i * .4) % 1 * .16; }); parts.blush.forEach(m => m.visible = !!f.blush); parts.sweat.visible = !!f.sweat; parts.sweat.position.y = .45 - (T * .8 % 1) * .12;
    const green = TOON.mat(f.skin ? '#b9cf8e' : skin); parts.skins.forEach(m => m.material = green); };
  head.traverse(m => { if (m.isMesh && m.userData.id != I.skin) m.castShadow = false; });  // Hair and hats would keep the face dark.
  return Object.assign(p, {hips, chest, head, tall: q.tall || 1});
}

// ---- animals: one body that can become many ----
const BEASTS = {dog: {c: '#c98a4b', belly: '#f3dcb8', ear: 'flop', tail: 'thin', snout: .16}, cat: {c: '#e8954a', belly: '#fff0d8', ear: 'up', tail: 'thin', snout: .06, s: .75}, fox: {c: '#e0702a', belly: '#fff3e2', ear: 'up', tail: 'bushy', snout: .2, sock: '#3a2a28'}, wolf: {c: '#8b919e', belly: '#e6e8ee', ear: 'up', tail: 'bushy', snout: .19, s: 1.1},
  rabbit: {c: '#b99a7c', belly: '#f7ece0', ear: 'long', tail: 'puff', snout: .05, s: .6, leg: .16}, mouse: {c: '#a9a4a8', belly: '#efe6e6', ear: 'round', tail: 'thin', snout: .1, s: .42, leg: .12}, rat: {c: '#857c80', belly: '#d8cccc', ear: 'round', tail: 'thin', snout: .13, s: .5, leg: .12},
  cow: {c: '#fbf7f0', belly: '#fbf7f0', ear: 'flop', tail: 'tuft', snout: .15, s: 1.5, horn: 1, spots: '#3a3236', nose: '#f0b0a8', fat: 1.2}, ox: {c: '#8a5a38', belly: '#b98a5e', ear: 'flop', tail: 'tuft', snout: .15, s: 1.6, horn: 1, fat: 1.25}, pig: {c: '#f4a9b0', belly: '#f9c8cc', ear: 'flop', tail: 'curl', snout: .1, leg: .2, fat: 1.35, nose: '#e88a94'},
  sheep: {c: '#f7f3ea', belly: '#f7f3ea', ear: 'flop', tail: 'puff', snout: .1, wool: 1, head: '#5a4c48', fat: 1.2}, goat: {c: '#e9e2d4', belly: '#fff', ear: 'flop', tail: 'puff', snout: .14, horn: 1}, horse: {c: '#9a5b34', belly: '#a86a40', ear: 'up', tail: 'long', snout: .24, s: 1.6, neck: .34, mane: '#3a2420', leg: .5}, deer: {c: '#b8743e', belly: '#f3e2c4', ear: 'up', tail: 'puff', snout: .17, s: 1.3, neck: .26, leg: .5, antler: 1},
  lion: {c: '#dda34a', belly: '#f3dba8', ear: 'round', tail: 'tuft', snout: .13, s: 1.4, mane: '#8a4a20', big: 1}, tiger: {c: '#ee8a2e', belly: '#fff3e2', ear: 'round', tail: 'thin', snout: .12, s: 1.4, stripe: 1}, leopard: {c: '#e6b358', belly: '#fff0d0', ear: 'round', tail: 'thin', snout: .12, s: 1.2, spots: '#4a3222'}, bear: {c: '#7a4c30', belly: '#8f5e3e', ear: 'round', tail: 'puff', snout: .14, s: 1.5, fat: 1.35},
  panda: {c: '#f7f7f7', belly: '#fff', ear: 'round', tail: 'puff', snout: .1, s: 1.4, fat: 1.35, sock: '#2c2a30', earc: '#2c2a30'}, elephant: {c: '#a3abb8', belly: '#b6bdc8', ear: 'sail', tail: 'tuft', snout: .06, s: 1.9, fat: 1.35, trunk: 1}, camel: {c: '#d1a05c', belly: '#dcb272', ear: 'round', tail: 'tuft', snout: .2, s: 1.6, neck: .4, leg: .52, hump: 1}, monkey: {c: '#8a5a3a', belly: '#e6bf98', ear: 'round', tail: 'curl', snout: .09, s: .85},
  hamster: {c: '#e0a860', belly: '#fff3e0', ear: 'round', tail: 'puff', snout: .04, s: .5, leg: .1, fat: 1.35}, hedgehog: {c: '#8a6a50', belly: '#f0dcc0', ear: 'round', tail: 'puff', snout: .14, s: .5, leg: .1, spikes: 1}, badger: {c: '#6f6c74', belly: '#2f2d33', ear: 'round', tail: 'puff', snout: .17, s: .8, leg: .18}, giraffe: {c: '#efc060', belly: '#f7dc9c', ear: 'up', tail: 'tuft', snout: .2, s: 1.6, neck: .85, leg: .6, spots: '#a8642e'}};
BEASTS.chipmunk = BEASTS.squirrel = {...BEASTS.hamster, c: '#c0703a', tail: 'bushy'}; BEASTS.zebra = {...BEASTS.horse, c: '#f7f7f7', stripe: 1, mane: '#2c2a30'}; BEASTS.boar = {...BEASTS.pig, c: '#6d5246', belly: '#7d6154', nose: '#a87c74'}; BEASTS.ram = BEASTS.ewe = BEASTS.sheep; BEASTS.poodle = {...BEASTS.sheep, head: '#f7f3ea', s: .8}; BEASTS.buffalo = {...BEASTS.ox, c: '#55443e'}; BEASTS.raccoon = {...BEASTS.badger, tail: 'bushy'}; BEASTS.skunk = {...BEASTS.badger, c: '#2f2d33', tail: 'bushy'};
function face4(head, z, y, r, gap, id) { return [-1, 1].map(s => { const e = group(ball(r, '#ffffff', {id: 240, size: [.9, 1.1, .6]}), ball(r * .62, '#241a1a', {id: 241, at: [0, 0, r * .36], size: [1, 1.15, .6]}), ball(r * .2, '#ffffff', {id: 242, noline: 1, at: [r * .2, r * .3, r * .72]})); e.position.set(s * gap, y, z); e.rotation.y = s * .35; head.add(e); return e; }); }
function beast(kind) {
  const q = BEASTS[kind], leg = q.leg ?? .32, fat = q.fat || 1, coat = q.stripe || q.spots ? painted(q.c, (g, w, r) => { g.fillStyle = q.spots || '#2c2420'; for (let i = 0; i < (q.stripe ? 13 : 26); i++) { const x = r() * w, y = r() * w; g.beginPath(); if (q.stripe) { g.moveTo(i * w / 13, 0); g.quadraticCurveTo(i * w / 13 + 26, w * .3, i * w / 13 + 6, w * .55); g.quadraticCurveTo(i * w / 13 + 6, w * .3, i * w / 13 - 8, 0); } else g.ellipse(x, y, 18 + r() * 30, 16 + r() * 22, r() * 3, 0, TAU_); g.fill(); } }) : TOON.mat(q.c);
  const p = group(), body = group(), head = group(), y = leg + .2 * fat, id = 251; body.position.y = y; p.add(body);
  body.add(ball(.24 * fat, coat, {id, size: [.92, .95, 1.55]}), ball(.2 * fat, q.belly, {id: 249, at: [0, -.062 * fat, .02], size: [.86, .84, 1.5]}));
  if (q.wool) for (let i = 0; i < 26; i++) { const a = i * 2.4, u = 1 - i / 13; body.add(ball(.12, q.c, {id: 250, at: [Math.sin(a) * Math.sqrt(1 - u * u) * .26, u * .2 + .04, Math.cos(a) * Math.sqrt(1 - u * u) * .36]})); }
  if (q.spikes) for (let i = 0; i < 60; i++) { const a = i * 2.4, u = 1 - i / 48; if (u > -.25) { const v = new THREE.Vector3(Math.sin(a) * Math.sqrt(1 - u * u), Math.max(0, u), Math.cos(a) * Math.sqrt(1 - u * u) - .2).normalize(), m = cone(.035, .16, '#5b4334', {id: 250, n: 6, at: [v.x * .25, v.y * .26, v.z * .38]}); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v); body.add(m); } }
  if (q.hump) body.add(ball(.17, coat, {id, at: [0, .22, 0], size: [.8, 1.1, 1]}));
  const nk = q.neck || .1, hz = .34 * fat + nk * .3, hy = .16 + nk; body.add(tube([[0, .04, .24 * fat], [0, .1 + nk * .5, .3 * fat + nk * .16], [0, hy, hz]], .105, coat, {id})); head.position.set(0, hy + .08, hz + .05); body.add(head);
  const hc = q.head || coat, big = q.big ? 1.1 : 1; head.add(ball(.19 * big, hc, {id: q.head ? 239 : id, size: [1, .95, 1]}));
  if (q.snout) head.add(ball(.11, q.head ? q.head : q.belly, {id: 238, at: [0, -.05, .13 + q.snout * .42], size: [.95, .72, .7 + q.snout * 3.2]}), ball(.034, q.nose || '#2a2022', {id: 237, at: [0, -.01, .16 + q.snout * 1.02], size: [1.3, .9, 1]}));
  p.eyes = face4(head, .15, .055, .05, .095);
  if (q.trunk) head.add(tube([[0, -.02, .16], [0, -.12, .3], [0, -.34, .34], [0, -.46, .28], [0, -.5, .36]], .055, q.c, {id}));
  const ear = {up: () => cone(.07, .17, hc, {id: 236, at: [0, .08, 0]}), long: () => pill(.05, .26, q.c, {id: 236, at: [0, .17, 0], size: [1, 1, .5]}), round: () => ball(.075, q.earc || q.c, {id: 236, at: [0, .02, 0], size: [1, 1, .4]}), flop: () => ball(.075, q.head || q.c, {id: 236, at: [.05, -.05, 0], size: [.6, 1.35, .4]}), sail: () => ball(.2, q.c, {id: 236, at: [.13, -.08, -.04], size: [.9, 1.2, .16]})}[q.ear];
  p.ears = [-1, 1].map(s => { const e = group(ear()); if (s < 0) e.scale.x = -1; e.position.set(s * .115, .13, -.01); e.rotation.z = -s * .25; head.add(e); return e; });
  if (q.horn) for (const s of [-1, 1]) head.add(tube([[s * .1, .14, 0], [s * .2, .18, 0], [s * .23, .3, .02]], .025, '#e8dcc0'));
  if (q.antler) for (const s of [-1, 1]) head.add(tube([[s * .07, .16, 0], [s * .16, .32, -.04], [s * .13, .5, 0]], .018, '#8a6644'), tube([[s * .15, .31, -.03], [s * .27, .4, .04]], .015, '#8a6644'));
  if (q.mane) q.big ? head.add(...Array.from({length: 14}, (_, i) => ball(.12, q.mane, {id: 235, at: [Math.sin(i * .449) * .2, Math.cos(i * .449) * .2, -.05]}))) : body.add(...Array.from({length: 6}, (_, i) => ball(.06, q.mane, {id: 235, at: [0, .2 + (hy - .02) * i / 5, .16 * fat + (hz - .22) * i / 5], size: [.6, 1.2, 1]})));
  p.legs = [[-1, 1], [1, 1], [-1, -1], [1, -1]].map(([s, f]) => { const g = group(pill(.062 * Math.sqrt(fat), leg, coat, {id, at: [0, -leg / 2, 0]}), ball(.075, q.sock || q.belly, {id: 234, at: [0, -leg - .02, .025], size: [1, .62, 1.25]})); g.position.set(s * .13 * fat, -.12, f * .24 * fat); body.add(g); return g; });
  const tail = p.tail = group(); tail.position.set(0, .08, -.36 * fat); body.add(tail);
  if (q.tail == 'bushy') tail.add(ball(.1, q.c, {id: 233, at: [0, .06, -.16], size: [1, 1, 2.1], turn: [.35, 0, 0]}), ball(.07, q.belly, {id: 232, at: [0, .15, -.33], size: [1, 1, 1.4], turn: [.35, 0, 0]})); else if (q.tail == 'puff') tail.add(ball(.075, q.belly, {id: 233})); else if (q.tail == 'curl') tail.add(ring(.06, .017, q.c, {arc: 5, at: [0, .05, -.04]}));
  else if (q.tail == 'long') tail.add(tube([[0, 0, 0], [0, 0, -.1], [0, -.3, -.16]], .05, q.mane, {id: 233})); else tail.add(tube([[0, 0, 0], [0, .02, -.12], [0, .16, -.24]], .024, q.c, {id: 233}), q.tail == 'tuft' && ball(.045, q.mane || '#3a2a24', {at: [0, .17, -.25]}));
  p.act = (T, going) => { const w = T * (going ? 11 : 0); p.legs.forEach((g, i) => g.rotation.x = going ? Math.sin(w + (i == 0 || i == 3 ? 0 : Math.PI)) * .65 : 0); body.position.y = y + (going ? Math.abs(Math.sin(w)) * .04 : Math.sin(T * 2.4) * .006); tail.rotation.y = Math.sin(T * 6) * .4; head.rotation.x = Math.sin(T * 1.9) * .07; head.rotation.y = going ? 0 : Math.sin(T * .9) * .22; p.ears.forEach((e, i) => e.rotation.x = Math.sin(T * 3 + i) * .06); };
  return Object.assign(p, {high: (y + hy + .32), size: q.s || 1, beast: true});
}
const BIRDS = {chicken: ['#fbf6ec', '#e84a3a', 1], rooster: ['#c9622e', '#e84a3a', 1], bird: ['#4a9be0', '#f7f3ea', 0], eagle: ['#6a4630', '#fbf6ec', 0], duck: ['#f7d548', '#f7d548', 0], owl: ['#a0764e', '#e8d2aa', 0], penguin: ['#2f3440', '#ffffff', 0], parrot: ['#e23f35', '#3a7fe0', 0], dove: ['#f7f7fb', '#fff', 0], swan: ['#ffffff', '#fff', 0], turkey: ['#7a4c34', '#d8392b', 1], flamingo: ['#ff9fb4', '#ffc4d0', 0], crow: ['#2c2c36', '#3a3a46', 0], goose: ['#ffffff', '#fff', 0], chick: ['#ffe05a', '#ffe05a', 0], raven: ['#26262e', '#3a3a46', 0]};
BIRDS['baby chick'] = BIRDS['hatching chick'] = BIRDS.chick;
function bird(kind) { const [c, b, comb] = BIRDS[kind], tall = kind == 'flamingo' ? .55 : .14, p = group(), body = group(), head = group(); body.position.y = tall + .2; p.add(body);
  body.add(ball(.22, c, {id: 251, size: [.9, .95, 1.2]}), ball(.18, comb ? c : b, {id: 249, at: [0, -.03, .07], size: [.86, .9, 1.05]})); head.position.set(0, kind == 'flamingo' || kind == 'swan' || kind == 'goose' ? .46 : .26, .16); body.add(head, tube([[0, .08, .12], [0, .2, .2], [0, head.position.y, .16]], .07, c, {id: 251}));
  head.add(ball(.14, kind == 'eagle' ? b : c, {id: 251}), cone(.05, .14, '#f5a02c', {at: [0, -.02, .18], turn: [1.6, 0, 0]})); if (comb) for (let i = 0; i < 3; i++) head.add(ball(.04, '#e23f35', {id: 236, at: [0, .15, .05 - i * .05]})); p.eyes = face4(head, .09, .04, .038, .07);
  const wings = [-1, 1].map(s => { const g = group(ball(.16, c, {id: 250, at: [s * .05, -.1, -.03], size: [.3, 1, 1.35]})); g.position.set(s * .17, .1, 0); body.add(g); return g; }); body.add(cone(.1, .26, c, {id: 233, at: [0, .06, -.28], turn: [-1.9, 0, 0], size: [1, 1, .45]}));
  for (const s of [-1, 1]) p.add(can(.014, .014, tall + .08, '#f08a24', {at: [s * .08, tall / 2 + .03, 0]}), box(.09, .02, .13, '#f08a24', {at: [s * .08, .012, .03]}));
  p.act = (T, going) => { wings.forEach((g, i) => g.rotation.z = (i ? 1 : -1) * (going ? .9 + Math.sin(T * 16) * .8 : .05 + Math.max(0, Math.sin(T * 2)) * .1)); head.position.z = .16 + Math.max(0, Math.sin(T * 5)) * .03; body.position.y = tall + .2 + Math.sin(T * 3) * .006; }; return Object.assign(p, {high: tall + .64, size: kind.includes('chick') && kind != 'chicken' ? .5 : .9, beast: true}); }
const FISH = {fish: '#3f9be0', 'tropical fish': '#ffb52e', shark: '#7d8ea3', whale: '#4a78b8', dolphin: '#7fa6cf', blowfish: '#f3c04a'};
FISH['spouting whale'] = FISH.whale;
function fish(kind) { const c = FISH[kind], p = group(), body = group(), long = /shark|whale|dolphin/.test(kind) ? 1.9 : 1.45, tail = group(mesh(new THREE.ConeGeometry(.17, .26, 4), c, {id: 233, at: [0, 0, -.1], turn: [1.57, 0, 0], size: [.25, 1, 1.25]})); body.position.y = .3; p.add(body); tail.position.z = -.24 * long;
  body.add(ball(.24, c, {id: 251, size: [.72, .92, long]}), ball(.2, '#f4f7fa', {id: 249, at: [0, -.055, .03], size: [.74, .82, long]}), cone(.1, .24, c, {id: 250, at: [0, .26, -.02], turn: [-.5, 0, 0], size: [.25, 1, 1]}), tail); for (const s of [-1, 1]) body.add(cone(.07, .22, c, {id: 250, at: [s * .2, -.08, .08], turn: [-.6, 0, s * 2.1], size: [1, 1, .3]})); p.eyes = face4(body, .24 * long * .72, .06, .045, .11); if (kind == 'shark') body.add(...Array.from({length: 7}, (_, i) => cone(.02, .05, '#ffffff', {at: [-.075 + i * .025, -.075, .205 * long * 1.03 - Math.abs(i - 3) * Math.abs(i - 3) * .007], turn: [3.14, 0, 0], light: 1})));
  p.act = (T, going) => { tail.rotation.y = Math.sin(T * (going ? 13 : 5)) * .6; body.rotation.y = Math.sin(T * (going ? 13 : 5) + 1) * .08; body.position.y = .3 + Math.sin(T * 2) * .02; }; return Object.assign(p, {high: .62, size: long > 1.5 ? 1.6 : .9, beast: true, swims: true}); }

// Takes away the plain color around a painted thing, from the edge inward, so a green leaf on a green ground stays if the ink goes around it.
// l and t: where the picture begins. A picture that is already cut out stays as it is.
function cutOut(g, N, l, t) {
  const im = g.getImageData(0, 0, N, N), a = im.data, at = (x, y) => (y * N + x) * 4, R = N - 1 - l, B = N - 1 - t, rim = [];
  for (let x = l; x <= R; x += 4) rim.push(at(x, t), at(x, B)); for (let y = t; y <= B; y += 4) rim.push(at(l, y), at(R, y));
  if (rim.filter(i => a[i + 3] > 200).length < rim.length * .9) return;
  const mid = k => rim.map(i => a[i + k]).sort((p, q) => p - q)[rim.length >> 1], c = [mid(0), mid(1), mid(2)], far = i => Math.hypot(a[i] - c[0], a[i + 1] - c[1], a[i + 2] - c[2]), hue = (r, u, b) => { const s = r + u + b + 1; return [r / s, u / s, b / s]; }, C = hue(...c);
  const back = i => { const h = hue(a[i], a[i + 1], a[i + 2]); return far(i) < 70 || a[i] + a[i + 1] + a[i + 2] > 150 && Math.hypot(h[0] - C[0], h[1] - C[1], h[2] - C[2]) < .13; };  // The second one is its shadow.
  const seen = new Uint8Array(N * N), todo = rim.filter(back).map(i => i / 4); for (const i of todo) seen[i] = 1; let gone = 0;
  while (todo.length) { const i = todo.pop(), x = i % N, y = i / N | 0; gone++; for (const [p, q] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) if (p >= l && q >= t && p <= R && q <= B && !seen[q * N + p] && back(at(p, q))) { seen[q * N + p] = 1; todo.push(q * N + p); } }
  // A loud color, as his own drawings have it, is never part of the thing: what shows through a hole or a handle goes too.
  const loud = Math.max(...c) - Math.min(...c) > 140, high = [0, 1, 2].filter(k => c[k] > (Math.max(...c) + Math.min(...c)) / 2), low = [0, 1, 2].filter(k => !high.includes(k));
  if (loud) for (let y = t; y <= B; y++) for (let x = l; x <= R; x++) { const n = y * N + x; if (seen[n] || far(n * 4) > 45) continue; const hole = [n]; seen[n] = 1;
    for (let k = 0; k < hole.length; k++) { const u = hole[k] % N, v = hole[k] / N | 0; for (const [p, q] of [[u + 1, v], [u - 1, v], [u, v + 1], [u, v - 1]]) if (p >= l && q >= t && p <= R && q <= B && !seen[q * N + p] && back(at(p, q))) { seen[q * N + p] = 1; hole.push(q * N + p); } }
    if (hole.length < N * N * .0002) for (const k of hole) seen[k] = 0; }
  const full = (R - l + 1) * (B - t + 1); if (gone < full * .1 || gone > full * .97) throw new Error('the thing could not be cut out');
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const i = y * N + x; if (x < l || x > R || y < t || y > B || seen[i]) a[i * 4 + 3] = 0; }
  for (let y = t + 1; y < B; y++) for (let x = l + 1; x < R; x++) { const i = y * N + x; if (!seen[i] && (seen[i - 1] || seen[i + 1] || seen[i - N] || seen[i + N])) { const j = i * 4; a[j + 3] = 0; } }  // The rim has some of the color in it.
  if (loud) for (let y = t + 4; y < B - 4; y++) for (let x = l + 4; x < R - 4; x++) { const i = y * N + x, j = i * 4; if (seen[i] || !(seen[i - 4] || seen[i + 4] || seen[i - 4 * N] || seen[i + 4 * N] || seen[i - 2] || seen[i + 2] || seen[i - 2 * N] || seen[i + 2 * N])) continue;
    const m = Math.min(...high.map(k => a[j + k])) - Math.max(...low.map(k => a[j + k])); if (m > 0) for (const k of high) a[j + k] -= m; }  // And a little further in, only the color is taken out.
  g.putImageData(im, 0, 0);
}
// A picture of anything, blown up like a cushion, so that it can stand among solid things.
async function cushion(url) {
  const im = new Image(); await new Promise((k, no) => { im.onload = k; im.onerror = () => no(new Error('a picture could not be opened')); im.src = url; }); const N = 1024, M = 128, cv = document.createElement('canvas'); cv.width = cv.height = N; const g = cv.getContext('2d', {willReadFrequently: true}), k = N * .94 / Math.max(im.width || N, im.height || N), w = (im.width || N) * k, h = (im.height || N) * k; g.drawImage(im, (N - w) / 2, (N - h) / 2, w, h); cutOut(g, N, Math.ceil((N - w) / 2) + 2, Math.ceil((N - h) / 2) + 2);
  // How far every point is from the edge, below zero outside, so that front and back meet exactly there and not in saw teeth.
  const a = g.getImageData(0, 0, N, N).data, I = new Float32Array(N * N), O = new Float32Array(N * N); let top = N, bottom = 0, left = N, right = 0;
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const n = y * N + x, yes = a[n * 4 + 3] > 127; I[n] = yes ? 9999 : 0; O[n] = yes ? 0 : 9999; if (yes) { top = Math.min(top, y); bottom = Math.max(bottom, y); left = Math.min(left, x); right = Math.max(right, x); } }
  for (const f of [I, O]) { const near = (n, m, c) => { if (f[m] + c < f[n]) f[n] = f[m] + c; };
    for (let y = 1; y < N - 1; y++) for (let x = 1; x < N - 1; x++) { const n = y * N + x; near(n, n - 1, 1); near(n, n - N, 1); near(n, n - N - 1, 1.41); near(n, n - N + 1, 1.41); }
    for (let y = N - 2; y > 0; y--) for (let x = N - 2; x > 0; x--) { const n = y * N + x; near(n, n + 1, 1); near(n, n + N, 1); near(n, n + N + 1, 1.41); near(n, n + N - 1, 1.41); } }
  const thick = N * .13, d = new Float32Array((M + 1) * (M + 1)); for (let j = 0; j <= M; j++) for (let i = 0; i <= M; i++) { const n = Math.min(N - 1, Math.round(j * N / M)) * N + Math.min(N - 1, Math.round(i * N / M)), e = (I[n] - O[n]) / thick; d[j * (M + 1) + i] = e >= 1 ? 1 : e > 0 ? 1 - (1 - e) * (1 - e) : Math.max(-.4, 2 * e); }
  const map = new THREE.CanvasTexture(cv); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8; const size = Math.max(right - left, bottom - top) / N || 1;
  return () => { const mat = TOON.mat('#ffffff', {map, cut: 1, both: 1}), p = group(), id = TOON.id(); for (const s of [1, -1]) { const geo = new THREE.PlaneGeometry(1, 1, M, M), v = geo.attributes.position; for (let n = 0; n < v.count; n++) { v.setZ(n, s * .13 * d[n]); } geo.computeVertexNormals(); if (s < 0) { const m = geo.attributes.normal; for (let n = 0; n < m.count; n++) m.setXYZ(n, -m.getX(n), -m.getY(n), -m.getZ(n)); } p.add(mesh(geo, mat, {id})); }
    const g = group(p); p.position.set(.5 - (left + right) / 2 / N, bottom / N - .5, 0); g.scale.setScalar(1 / size); return Object.assign(group(g), {high: (bottom - top) / N / size, size: 1, flat: true}); };
}
