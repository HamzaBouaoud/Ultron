"use strict";
/* Ultron's core: a see-through globe of about 10,000 glowing lines, drawn live on the graphics card.
   Every line belongs to the shell, the bright band, a thread, the bright centre or a spark.
   The graphics card moves them all: they turn, open, ripple with the voice and avoid the mouse. */

const ECHOES = 24;               // the last loudness values; they travel from the centre outwards

const PIXELS = 900_000;

const FRAGMENTS = `#version 300 es
precision highp float;
layout(location = 0) in vec4 one;     // one end of the line, kind (1 is a spark, 2 circles outside)
layout(location = 1) in vec4 two;     // the other end, speed
layout(location = 2) in vec4 look;    // width, brightness, random number, layer
uniform vec2 size, place;             // in pixels
uniform vec3 mouse;                   // in core units, and how strongly it pushes
uniform vec2 gaze;                    // where the mouse is: the globe turns towards it
uniform float radius, time, spin, open, level, heat, wide, built, shape, echo[${ECHOES}];
out vec3 along;               // place across and along the line, and its half length, in widths
out float shine;

mat2 turn(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }

float heard(float r) {                // how loud it was when the ripple at this radius started
  float at = clamp(r, 0., 1.2) * ${(ECHOES - 1) / 1.21};
  int i = int(at);
  return mix(echo[i], echo[min(i + 1, ${ECHOES - 1})], fract(at));
}

float arrived;                        // 0 while this line is still flying in

// Advanced mode: the globe opens into three crossed rings around the bright centre.
vec3 rings(vec3 p, float seed) {
  float a = atan(p.z, p.x) + spin * .55;
  float r = (.98 + .07 * fract(seed * 37.)) * smoothstep(.0, .3, length(p.xz));
  vec3 ring = vec3(cos(a) * r, p.y * .05, sin(a) * r);
  ring.yz *= turn(.52 + floor(seed * 2.999) * 2.0944);
  return mix(p, ring, smoothstep(seed * .4, seed * .4 + .6, shape));
}

vec3 spot(vec3 p, float life, out float sound) {   // 1 is the radius of the globe
  float seed = look.z, layer = look.w;
  bool spark = one.w == 1., outside = one.w == 2.;
  if (spark) p *= 1. + life * (1.2 + 2. * seed);
  else if (!outside && layer == 1.) p = rings(p, seed);
  // At the start every line flies to its place: first the centre, then the shell, then the arcs.
  float late = .42 * min(length(p), 1.) + .12 * seed;
  arrived = smoothstep(late, late + .45, built);
  p.xz *= turn((1. - arrived) * 1.6);
  p *= mix(1.7 + seed, 1., arrived);
  // Layer 0 faces you and turns like a wheel. The others turn like a globe.
  float angle = spin * two.w;
  if (layer < .5) p.xy *= turn(angle); else p.xz *= turn(angle);
  float lean = layer < 1.5 ? .30 : layer < 2.5 ? 1.02 : .12;
  if (layer < .5) lean = 0.;
  float side = mod(layer, 2.) * 2. - 1.;
  p.yz *= turn(lean + .13 * sin(time * .31 + layer) + side * open * .22 + mouse.y * mouse.z * .3);
  p.xy *= turn((layer < .5 ? 0. : -.16) + .09 * sin(time * .19 + layer * 2.) + side * open * .16);
  if (!outside) { p.yz *= turn(gaze.y * .30); p.xz *= turn(-gaze.x * .42); }
  p.xz *= turn(.16 * sin(time * .23 + layer * .7) - mouse.x * mouse.z * .3);
  // Sound starts at the centre and runs outwards over the globe.
  sound = heard(length(p.xy));
  float wave = sin(p.x * 6. + time * 2.6) * sin(p.y * 7. - time * 2.1) + .6 * sin(p.z * 8. + time * 3.);
  float push = .012 * sin(time * .9 + p.y * 4.) + sound * (.05 + .085 * wave + .16 * (seed - .4));
  if (!outside) push += max(sin(p.x * 2.3 + time * .21) * sin(p.y * 2.9 - time * .16) - .45, 0.) * seed * seed * .35;
  p *= 1. + push * (outside ? .3 : 1.) * smoothstep(.0, .5, length(p));
  p *= .94 + .08 * open + .05 * level;
  if (!outside) p.x *= 1.07;
  p.xy *= 3.1 / (3.1 - p.z);
  vec2 away = p.xy - mouse.xy;
  p.xy += away / (length(away) + .05) * exp(-dot(away, away) * 14.) * .24 * mouse.z;
  return p;
}

void main() {
  vec2 corner = vec2(gl_VertexID % 2, gl_VertexID / 2) * 2. - 1.;
  float seed = look.z, life = fract(seed * 17. + time * (.10 + .16 * seed));
  float sound, unused;
  vec3 a = spot(one.xyz, life, sound), b = spot(two.xyz, life, unused);
  vec2 p = a.xy * radius, q = b.xy * radius, line = q - p;
  line = length(line) > .01 ? normalize(line) : vec2(1., 0.);
  float front = clamp(a.z, 0., 1.);
  float width = max(look.x * radius * .0050 * (1. + front * front * .7), .72) * wide;
  vec2 at = place + mix(p, q, corner.x * .5 + .5) + (line * corner.x + vec2(-line.y, line.x) * corner.y) * width;
  float flicker = .72 + .28 * sin(time * (2. + 7. * seed) + seed * 60.);
  flicker *= step(.07, fract(sin(floor(time * (3. + 5. * seed)) * 12.99 + seed * 78.2) * 43758.5));
  shine = look.y * flicker * (.80 + .20 * heat) * (.60 + .40 * clamp(a.z + .5, 0., 1.5)) * (1. + sound * 1.9);
  shine *= arrived * arrived;
  if (one.w == 1.) shine *= sin(life * 3.1416) * (.45 + level * 1.4 + open * .5);
  // Keep the words below the core easy to read.
  shine *= 1. - .92 * smoothstep(.36, .20, abs(a.x)) * smoothstep(-.80, -.94, a.y);
  float half_ = length(q - p) * .5 / width;
  along = vec3(corner.y, corner.x * (half_ + 1.), half_);
  gl_Position = vec4(at / size * 2. - 1., 0., 1.);
}`;

const LIGHT = `#version 300 es
precision highp float;
in vec3 along;
in float shine;
uniform float glow;
out vec4 colour;
void main() {
  float past = max(abs(along.y) - along.z, 0.);     // round, soft ends
  float edge = max(1. - along.x * along.x - past * past, 0.);
  float light = shine * edge * edge * glow;
  vec3 glows = min(vec3(1., .20, .085) * light + vec3(.25, .34, .24) * light * light * .8, 1.);
  colour = vec4(glows, max(glows.r, max(glows.g, glows.b)));       // dark means see-through
}`;

const BACKDROP = `#version 300 es
precision highp float;
uniform vec2 size, place;
uniform float radius, time, level, heat;
out vec4 colour;
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453); }
void main() {
  vec2 p = (gl_FragCoord.xy - place) / radius;
  float d = dot(p, p);
  vec3 light = vec3(1., .16, .06) * (.10 / (.5 + d * 1.7) + .22 / (1. + d * 60.)) * (.35 + heat * .45 + level * .9);
  vec2 uv = gl_FragCoord.xy / size.y;
  for (float i = 1.; i < 4.; i++) {              // drifting dust
    vec2 grid = uv * (5. + i * 3.) + vec2(sin(time * .05 * i), -time * (.05 + .03 * i));
    vec2 cell = floor(grid), off = (vec2(hash(cell + 3.), hash(cell + 9.)) - .5) * .7;
    float chance = hash(cell + i * 17.);
    light += vec3(1., .16, .06) * step(.90, chance) * smoothstep(.030, .0, length(fract(grid) - .5 - off)) * (.4 + .6 * sin(time * 2. + chance * 90.)) * .6;
  }
  light = clamp(light + (hash(gl_FragCoord.xy) - .5) * .008, 0., 1.);
  colour = vec4(light, max(light.r, max(light.g, light.b)));
}`;

/** The shape: where every line belongs. It is the same at each start. */
function fragments() {
  let last = 11;
  const chance = () => (last = (last * 16807) % 2147483647) / 2147483647;
  const about = (middle, spread) => middle + (chance() + chance() + chance() - 1.5) / 1.5 * spread;
  const { sin, cos, sqrt, PI } = Math, round = PI * 2;
  const all = [];
  const add = (layer, speed, one, two, width, bright, kind = 0) => all.push([...one, kind, ...two, speed, width, bright, chance(), layer]);
  const ball = (around, up, r = 1) => [cos(around) * cos(up) * r, sin(up) * r, sin(around) * cos(up) * r];
  const wheel = (angle, r, z = 0) => [cos(angle) * r, sin(angle) * r, z];
  const flat = (angle, r, y = 0) => [cos(angle) * r, y, sin(angle) * r];
  const where = () => [chance() * round, Math.asin(chance() * 2 - 1)];
  // Lines through a row of points
  const thread = (layer, speed, points, width, bright) => {
    for (let i = 1; i < points.length; i += 1) add(layer, speed, points[i - 1], points[i], width, bright(i / points.length));
  };
  const SHELL = 0.42;

  // Fine dashes all over the shell, in patches with holes between them
  for (let i = 0; i < 9000 && all.length < 2700; i += 1) {
    const [a, u] = where();
    const patch = sin(a * 2 + u * 3) * sin(a * 3 - u * 5 + 1) + 0.6 * sin(a * 7 + u * 4);
    if (patch < chance() * 1.3 - 0.55) continue;
    const r = about(0.985, 0.045), along = chance() < 0.65, long = 0.006 + chance() * chance() * 0.05;
    add(1, SHELL, ball(a, u, r), along ? ball(a + long / Math.max(cos(u), 0.25), u, r) : ball(a, u + long, r), 0.6 + chance() * chance() * 1.7, 0.20 + chance() * chance() * 0.95);
  }
  // Threads that wander over the shell
  for (let i = 0; i < 80; i += 1) {
    let [a, u] = where(), way = chance() * round;
    const points = [];
    for (let k = 0; k < 17; k += 1) {
      points.push(ball(a, u, about(0.99, 0.02)));
      way += about(0, 0.75);
      a += cos(way) * 0.055 / Math.max(cos(u), 0.3);
      u += sin(way) * 0.055;
    }
    const power = 0.22 + chance() * 0.5;
    thread(1, SHELL, points, 0.7 + chance() * 0.6, (part) => power * sin(part * PI) + 0.08);
  }
  // Bright knots on the shell
  const knots = [];
  for (let i = 0; i < 46; i += 1) {
    const [a, u] = where(), wide = 0.03 + chance() * 0.07;
    knots.push(ball(a, u));
    for (let k = 0; k < 13; k += 1) {
      const x = about(a, wide), y = about(u, wide * 0.7);
      add(1, SHELL, ball(x, y), ball(x + about(0, 0.05), y + about(0, 0.02)), 0.9 + chance() * 1.9, 0.45 + chance() * 0.75);
    }
  }
  // The bright band, which leans around the globe
  for (let strand = 0; strand < 10; strand += 1) for (let i = 0; i < 150; i += 1) {
    const a = (i / 150) * round, power = 0.5 + 0.5 * sin(a * 2 + 0.6) * sin(a * 3 + strand * 0.25);
    if (power < 0.12) continue;
    const y = 0.34 + (strand - 4.5) * 0.013 + 0.02 * sin(a * 5 + strand), r = sqrt(1 - y * y) * 1.01;
    add(1, SHELL, flat(a, r, y), flat(a + round / 150, r, y + about(0, 0.006)), (strand % 3 ? 1.0 : 2.7) * (0.6 + 0.6 * chance()), 0.20 + power * 0.75);
  }
  // Rings inside, seen from the side
  for (const [r, count, speed, bright, width] of [[0.82, 320, -0.5, 0.6, 1.2], [0.79, 300, -0.5, 0.4, 0.9], [0.70, 240, 0.6, 0.5, 1], [0.58, 270, -0.8, 0.85, 1.9], [0.55, 240, -0.8, 0.6, 1.1], [0.44, 180, 0.9, 0.65, 1.3], [0.31, 160, -1.2, 0.9, 1.5]]) {
    for (let i = 0; i < count; i += 1) {
      const a = (i / count) * round;
      if (sin(a * 2 + r * 20) + 0.7 * sin(a * 5 + r * 9) < -0.6) continue;
      const near = about(r, 0.02), y = about(0, 0.02);
      add(2, speed, flat(a, near, y), flat(a + round / count * (0.6 + chance() * 0.8), near, y), width * (0.6 + chance() * 0.8), bright * (0.5 + chance() * 0.8));
    }
  }
  // The centre
  for (const [r, count, width, bright, speed] of [[0.145, 150, 2.2, 0.60, 1.6], [0.165, 90, 1.0, 0.55, -1.1], [0.075, 70, 1.5, 0.80, -2.4], [0.215, 90, 0.9, 0.38, 0.9]]) {
    for (let i = 0; i < count; i += 1) {
      const a = (i / count) * round, near = about(r, 0.012);
      add(0, speed, wheel(a, near, 0.05), wheel(a + round / count * 1.5, near, 0.05), width * (0.6 + 0.8 * chance()), bright * (0.55 + 0.45 * sin(a * 2 + r * 30)) + 0.1);
    }
  }
  for (let i = 0; i < 700; i += 1) {                       // mist around the centre
    const a = chance() * round, r = 0.05 + chance() * chance() * 0.36;
    add(0, 1.3 - r * 2, wheel(a, r, about(0, 0.12)), wheel(a + 0.05 + chance() * 0.22, r + about(0, 0.015), about(0, 0.12)), 0.6 + chance() * 1.3, 0.16 + chance() * 0.5);
  }
  // Threads from the centre to the top, to the bottom and to some knots
  const reach = (goal, spread, strands, width, bright) => {
    for (let k = 0; k < strands; k += 1) {
      const points = [], bend = [about(0, spread), about(0, spread * 0.4), about(0, spread)], start = 0.13 + chance() * 0.05;
      for (let i = 0; i <= 18; i += 1) {
        const part = i / 18, swing = sin(part * PI);
        points.push(goal.map((g, n) => g * (start + (1 - start) * part) + bend[n] * swing + about(0, 0.011) * swing));
      }
      thread(3, 0.24, points, width * (0.6 + chance() * 0.8), (part) => bright * (0.55 + 0.45 * sin(part * 9 + k)));
    }
  };
  for (const [x, z] of [[-0.16, 0.05], [-0.10, -0.05], [0.05, 0.1], [0.20, -0.1]]) reach([x, 0.98, z], 0.06, 4, 0.9, 0.62);
  for (const [x, z] of [[0.02, 0.05], [0.07, -0.06], [-0.05, 0]]) reach([x, -0.99, z], 0.05, 4, 0.9, 0.62);
  for (let i = 0; i < 20; i += 1) reach(knots[i], 0.16, 1, 0.75, 0.42);
  // Bright arcs with end marks, which circle around everything
  for (const [r, start, long, speed, width, bright] of [
    [1.30, 0.3, 0.6, 0.9, 1.7, 0.75], [1.30, 2.4, 0.6, 0.9, 1.7, 0.75], [1.30, 4.5, 0.6, 0.9, 1.7, 0.75],
    [1.38, 1.1, 1.7, -0.65, 0.9, 0.45], [1.38, 4.2, 1.7, -0.65, 0.9, 0.45], [1.45, 0, 0.3, 1.5, 1.4, 0.7], [1.45, PI, 0.3, 1.5, 1.4, 0.7]]) {
    const pieces = Math.round(long * 60);
    for (let i = 0; i < pieces; i += 1) add(0, speed, wheel(start + i / pieces * long, r), wheel(start + (i + 1.04) / pieces * long, r), width, bright, 2);
    for (const end of [start, start + long]) for (let k = 0; k < 3; k += 1) add(0, speed, wheel(end, r - 0.045), wheel(end, r + 0.01), width, bright, 2);
  }
  // Sparks that fly outwards
  for (let i = 0; i < 620; i += 1) {
    const [a, u] = where(), r = 0.18 + chance() * 0.45;
    add(1 + (i % 3), 0.35, ball(a, u, r), ball(a, u, r + 0.008 + chance() * 0.018), 0.7 + chance() * 1.2, 0.45 + chance() * 0.8, 1);
  }
  // In a random order, a part of the list still shows the whole shape.
  // The arcs come first, because they need every piece.
  for (let i = all.length - 1; i > 0; i -= 1) {
    const j = Math.floor(chance() * (i + 1));
    [all[i], all[j]] = [all[j], all[i]];
  }
  return all.sort((a, b) => (b[3] === 2) - (a[3] === 2));
}

let born = 0, ripple = 0;
const calm = (t) => t * t * (3 - 2 * t);

/** Let the lines fly together again, for example when the window opens. */
function assembleCore() { born = 0; }
/** One wave through the globe: something was really done. */
function rippleCore(strength) { ripple = strength; }

function startCore(canvas, read) {
  const gl = canvas.getContext("webgl2", { antialias: false, alpha: true, powerPreference: "low-power" });
  if (!gl) return false;
  const build = (...codes) => {
    const program = gl.createProgram();
    for (const [i, code] of codes.entries()) {
      const shader = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER);
      gl.shaderSource(shader, code);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(shader));
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
    const names = ["size", "place", "mouse", "gaze", "radius", "time", "spin", "open", "level", "heat", "wide", "built", "shape", "echo", "glow"];
    return { program, at: Object.fromEntries(names.map((name) => [name, gl.getUniformLocation(program, name)])) };
  };
  const backdrop = build("#version 300 es\nvoid main(){vec2 p=vec2(gl_VertexID%2,gl_VertexID/2)*4.-1.;gl_Position=vec4(p,0,1);}", BACKDROP);
  const pieces = build(FRAGMENTS, LIGHT);
  if (!backdrop || !pieces) return false;

  const list = fragments();
  const lines = gl.createVertexArray();
  gl.bindVertexArray(lines);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(list.flat()), gl.STATIC_DRAW);
  for (let i = 0; i < 3; i += 1) {
    gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(i, 4, gl.FLOAT, false, 48, i * 16);
    gl.vertexAttribDivisor(i, 1);
  }
  gl.blendFunc(gl.ONE, gl.ONE);

  const now = { open: 0, level: 0, heat: 0, x: 0.5, y: 0.5, zoom: 0.1 };
  const echo = new Float32Array(ECHOES);
  const mouse = { x: 0, y: 0, push: 0, moved: -9999 };
  let shape = 0;
  let last = 0, spin = 0, quality = 1.25, slow = 0, kick = 0, before = 0, steps = 0;
  addEventListener("pointermove", (e) => { if (!Number.isFinite(e.clientX)) return; mouse.x = e.clientX; mouse.y = e.clientY; mouse.moved = performance.now(); });

  function frame(time) {
    requestAnimationFrame(frame);
    const step = (time - last) / 1000;
    if (document.hidden || step < 1 / 48) return;
    const want = read(time);
    const active = time - mouse.moved < 1500;
    // Save power: smooth while something happens, a little slower at rest, and
    // slower again while the user works in another window.
    const wait = (want.busy && !want.still) || (active && !want.still) ? 1 / 48 : want.still || want.resting ? 1 / 12 : !document.hasFocus() ? 1 / 20 : 1 / 24;
    const settled = Math.abs(now.zoom - want.zoom) < 0.004 && born === 1 && shape === want.shape;
    if (step < wait - 0.004 && settled) return;
    last = time;
    // If the graphics card is busy with the local model, draw fewer pixels.
    if (want.busy) slow += ((step > 1 / 22 ? 1 : 0) - slow) * 0.04;
    if (slow > 0.6 && quality > 0.5) { quality -= 0.2; slow = 0; }
    // On a whole monitor, draw at most about 900,000 pixels. The glow hides the difference.
    const fine = Math.min(quality, Math.sqrt(PIXELS / Math.max(1, canvas.clientWidth * canvas.clientHeight)));
    const width = Math.round(canvas.clientWidth * fine), height = Math.round(canvas.clientHeight * fine);
    if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
    const pace = Math.min(step, 0.1);
    const ease = (name, speed) => { now[name] += (want[name] - now[name]) * Math.min(1, pace * speed); };
    ease("open", 5); ease("level", 16); ease("heat", 4);
    for (const name of ["x", "y", "zoom"]) want.still ? now[name] = want[name] : ease(name, 3.2);
    if (!want.still) spin += pace * want.spin;

    born = want.still ? 1 : Math.min(1, born + pace / 1.9);
    const way = want.shape - shape;
    shape = want.still ? want.shape : shape + Math.sign(way) * Math.min(Math.abs(way), pace / 1.6);
    if (ripple) { kick = Math.max(kick, ripple); ripple = 0; }

    // A change of mood sends one ripple through the core, and so does every sound.
    if (Math.abs(want.open - before) > 0.12 && !want.busy !== !(before > 0.12)) kick = 0.55;
    before = want.open;
    kick *= Math.exp(-pace * 7);
    for (steps += pace * 42; steps >= 1; steps -= 1) echo.copyWithin(1, 0);
    echo[0] = want.still ? 0 : Math.min(1, Math.max(now.level, kick));

    moveAll(time, pace, Math.max(want.level * (want.busy ? 1 : 0), 0));
    const radius = now.zoom * height * 0.64;
    const left = now.x * width + gaze.x * 10 * fine, up = (1 - now.y) * height - gaze.y * 8 * fine;
    const mx = (mouse.x * fine - left) / radius, my = (height - mouse.y * fine - up) / radius;
    const near = active && !want.still && Math.hypot(mx, my) < 1.5;
    mouse.push += ((near ? 1 : 0) - mouse.push) * Math.min(1, pace * 5);

    gl.viewport(0, 0, width, height);
    for (const { program, at } of [backdrop, pieces]) {
      gl.useProgram(program);
      gl.uniform2f(at.size, width, height);
      gl.uniform2f(at.place, left, up);
      gl.uniform3f(at.mouse, mx, my, mouse.push);
      gl.uniform2f(at.gaze, gaze.x, gaze.y);
      gl.uniform1f(at.radius, radius);
      gl.uniform1f(at.time, want.still ? 0 : (time / 1000) % 3600);
      gl.uniform1f(at.spin, spin);
      gl.uniform1f(at.built, born);
      gl.uniform1f(at.shape, calm(shape));
      gl.uniform1fv(at.echo, echo);
      for (const name of ["open", "level", "heat"]) gl.uniform1f(at[name], now[name]);
      if (program === backdrop.program) {
        gl.disable(gl.BLEND);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
    }
    // A small core needs fewer pieces. Every fourth one also gets a soft glow.
    const count = Math.round(list.length * Math.min(1, 0.25 + radius / 260));
    gl.enable(gl.BLEND);
    for (const [wide, glow, part] of [[7, 0.075, 0.25], [1, 1, 1]]) {
      gl.uniform1f(pieces.at.wide, wide);
      gl.uniform1f(pieces.at.glow, glow);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, Math.round(count * part));
    }
  }
  requestAnimationFrame(frame);
  return true;
}
