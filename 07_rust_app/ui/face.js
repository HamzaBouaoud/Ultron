/* Ultron's face while he talks: a 3D head, the .glb file in the storage folder. The model has bones for the jaw,
   the lips, the eyes and the eyelids. The sound of the voice moves the mouth. Without the model
   the globe stays. Nothing is drawn while the face is hidden. */

const FACE_CUT = 1.40;            // only what is above this height is drawn, in the model's metres
const BONES = [                   // name in the model, and the bone that carries it
  ["head neck lower"], ["head neck upper", 1], ["head jaw", 2],
  ["head lip lower left", 3], ["head lip lower right", 3], ["head lip upper left", 2], ["head lip upper right", 2],
  ["head mouth corner left", 2], ["head mouth corner right", 2], ["head eyeball left", 2], ["head eyeball right", 2],
  ["head eyelid upper left", 2], ["head eyelid upper right", 2], ["head eyelid lower left", 2], ["head eyelid lower right", 2],
  ["head eyebrow left 1", 2], ["head eyebrow right 1", 2], ["head eyebrow left 2", 2], ["head eyebrow right 2", 2],
];

const FACE_POINT = `#version 300 es
precision highp float;
layout(location=0) in vec3 at; layout(location=1) in vec3 way; layout(location=2) in vec4 along;
layout(location=3) in vec2 spot; layout(location=4) in vec4 bone; layout(location=5) in vec4 weight;
uniform mat4 bones[20]; uniform vec2 size;
out vec3 place, normal, home; out vec4 side; out vec2 uv;
void main(){
  // A longer skull and a stronger jaw than the model has.
  vec3 q=at; float head=smoothstep(1.86,1.90,at.y)*smoothstep(.16,.11,abs(at.x));
  q.y+=(at.y-1.90)*.085*head;
  float chin=smoothstep(1.90,1.86,at.y)*smoothstep(1.815,1.83,at.y)*smoothstep(.02,.07,at.z);
  q.x*=1.+.10*chin; q.z+=.004*chin;
  mat4 m=bones[int(bone.x)]*weight.x+bones[int(bone.y)]*weight.y+bones[int(bone.z)]*weight.z+bones[int(bone.w)]*weight.w;
  m/=max(dot(weight,vec4(1.)),.001);
  place=(m*vec4(q,1.)).xyz; normal=mat3(m)*way; side=vec4(mat3(m)*along.xyz,along.w); uv=spot; home=at;
  vec3 p=place-vec3(0.,1.868,0.);
  float far=1.45-p.z, zoom=5.35;
  gl_Position=vec4(p.x*zoom*size.y/size.x,p.y*zoom,far*1.02-.2,far);
}`;

const FACE_LIGHT = `#version 300 es
precision highp float;
in vec3 place, normal, home; in vec4 side; in vec2 uv;
uniform sampler2D paint, bumps, lights; uniform vec2 size; uniform float glow, shown, time; uniform bool eyes;
out vec4 color;
float soft(vec3 r,vec3 to,float wide,float edge){return smoothstep(wide-edge,wide+edge,dot(r,normalize(to)));}
/* The room that the metal mirrors: a wide soft window high on the left, a strip on the right, dark below. */
vec3 room(vec3 r,float rough){
  float e=.05+rough*.7;
  vec3 c=mix(vec3(.012,.015,.022),vec3(.15,.17,.19),smoothstep(-.35,.95,r.y));
  c+=vec3(.75,.77,.75)*soft(r,vec3(-.62,.62,.48),.80,e+.08);
  c+=vec3(2.6,2.65,2.5)*soft(r,vec3(-.50,.74,.45),.95,e*.6);
  c+=vec3(2.1,2.15,2.05)*soft(r,vec3(.88,.30,.35),.94,e*.7);
  c+=vec3(.35,.40,.46)*soft(r,vec3(.5,-.35,.8),.86,e+.1);
  return c;
}
float hash(vec2 p){return fract(sin(dot(p,vec2(41.3,289.1)))*43758.5);}
float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
void main(){
  vec3 h=vec3(abs(home.x),home.yz), n=normalize(normal), t=normalize(side.xyz-n*dot(n,side.xyz)), v=normalize(vec3(0.,1.868,1.45)-place);
  float nose=smoothstep(.034,.022,h.x)*smoothstep(1.905,1.92,h.y)*smoothstep(2.02,1.985,h.y)*smoothstep(.08,.10,h.z);
  float disc=length(h-vec3(.053,1.911,.058)), hollow=smoothstep(.041,.034,disc);
  float ring=length(h.xy-vec2(0.,1.853))+step(h.z,.09), muzzle=smoothstep(.050,.020,h.x)*smoothstep(1.907,1.902,h.y)*step(.09,h.z);
  vec3 bump=texture(bumps,uv).xyz*2.-1.; bump.xy*=mix(.62,.10,max(nose,muzzle)); bump.z=sqrt(max(1.-dot(bump.xy,bump.xy),.05));
  n=normalize(t*bump.x+cross(n,t)*side.w*bump.y+n*bump.z);
  float worn=noise(uv*38.)*.55+noise(uv*110.)*.3+noise(uv*vec2(60.,700.))*.15;     // stains and brushed lines
  n=normalize(n+(vec3(noise(uv*55.),noise(uv*55.+9.),noise(uv*55.+17.))-.5)*.10);
  if(dot(n,v)<0.) n=normalize(n-v*dot(n,v)*1.02);
  vec3 c=pow(texture(paint,uv).rgb,vec3(2.2)), lamp=pow(texture(lights,uv).rgb,vec3(1.6));
  float grey=min(c.g,c.b), wide=pow(textureLod(paint,uv,5.).g,2.2);
  float line=smoothstep(.25,.62,grey/max(wide,.004)), ao=smoothstep(.0,.040,grey);       // drawn grooves, shade
  float red=max(c.r-max(c.g,c.b)*1.6,0.);
  vec3 metal=mix(vec3(.045,.05,.06),mix(vec3(.50,.515,.52),vec3(.86,.875,.86),smoothstep(.02,.11,grey)),smoothstep(.004,.045,grey));
  metal*=mix(.42,1.,line)*mix(.80,1.12,smoothstep(.25,.7,worn));
  metal=mix(metal,vec3(.17,.19,.205)*mix(.75,1.15,smoothstep(.0,.022,h.x)),nose*.94);
  metal=mix(metal,vec3(.60,.63,.63),muzzle*.75);
  metal=mix(metal,metal*vec3(.10,.115,.14),hollow);
  metal*=mix(1.,.16,smoothstep(.0115,.0105,ring)); metal=mix(metal,vec3(.9),smoothstep(.0016,.0006,abs(ring-.0122)));
  ao=mix(ao,1.,muzzle*.8);
  float rough=.05+.13*worn, edge=pow(1.-max(dot(n,v),0.),5.);
  vec3 o=room(reflect(-v,n),rough)*(metal+(1.-metal)*edge*.5)*mix(.10,1.,ao);
  o+=metal*(.015+.13*max(dot(n,normalize(vec3(-.5,.65,.6))),0.))*ao;
  float power=1.+glow*1.8, rim=pow(1.-max(dot(n,v),0.),2.6)*smoothstep(.02,.10,abs(place.x));
  o+=vec3(1.,.10,.035)*rim*(.55+glow*.5)*mix(.4,1.,ao);     // the red light of the interface behind him
  o+=vec3(.95,.075,.03)*(pow(lamp.r,1.8)*.8+red*.40)*power*(.97+.03*sin(time*13.));
  float core=smoothstep(.0065,.004,disc)*1.1+smoothstep(.0022,.0008,abs(disc-.0105))*.8+hollow*exp(-disc*disc/.0003)*.10;
  o+=vec3(.75,.035,.02)*core*power*step(.03,h.x)*.5;        // the red heart of the discs
  if(eyes&&h.y>1.95){                                       // a deep red iris with bright glints
    vec2 e=vec2(h.x-.0405,home.y-1.9875); float d=length(e), rays=.7+.3*sin(atan(e.y,e.x)*26.);
    float iris=smoothstep(.0118,.0100,d), heart=smoothstep(.0042,.0030,d);
    o=vec3(.045,.02,.02)+vec3(.60,.035,.018)*iris*rays*(.6+glow*.8);
    o+=vec3(1.,.50,.40)*(heart*.7+smoothstep(.0012,.0004,abs(d-.0072))*.25)*(.8+glow*.8);
    o+=vec3(1.,.80,.74)*smoothstep(.0024,.0010,abs(abs(e.x)-.0085))*smoothstep(.006,.002,abs(e.y))*.55;    // bright glints
    o+=room(reflect(-v,n),.05)*.06;
  }else if(eyes){                                           // the throat: dark at the edges, embers in the middle
    float deep=exp(-pow(length((place.xy-vec2(place.x*.3,1.893))*vec2(28.,44.)),2.));
    o=o*.10+vec3(.8,.045,.015)*(.04+.75*glow*deep)*(.75+.25*sin(home.x*520.));
  }
  o*=mix(.34,1.,smoothstep(1.70,1.88,place.y))*mix(.84,1.38,smoothstep(1.90,2.06,place.y));             // the light falls on the head
  o=o*(2.51*o+.03)/(o*(2.43*o+.59)+.14);
  o=pow(clamp(o,0.,1.),vec3(1./2.2));
  vec2 f=gl_FragCoord.xy/size;                              // the chest and shoulders sink into the dark, the text stands there
  float fade=smoothstep(.02,.46,f.y)*smoothstep(0.,.24,min(f.x,1.-f.x)+.10*smoothstep(.45,.6,f.y))*shown;
  color=vec4(o*fade,fade);
}`;

/* ---------- Reading the model ---------- */

/** A .glb file is one block of text that describes the parts, then all the numbers. */
async function readModel(file) {
  const view = new DataView(file), length = view.getUint32(12, true);
  const info = JSON.parse(new TextDecoder().decode(new Uint8Array(file, 20, length)));
  const start = 28 + length;
  const numbers = (index) => {
    const a = info.accessors[index], block = info.bufferViews[a.bufferView];
    const wide = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 }[a.type];
    const [bytes, read] = { 5121: [1, "getUint8"], 5123: [2, "getUint16"], 5125: [4, "getUint32"], 5126: [4, "getFloat32"] }[a.componentType];
    const from = start + (block.byteOffset ?? 0) + (a.byteOffset ?? 0), step = block.byteStride ?? wide * bytes;
    const list = new Float32Array(a.count * wide);
    for (let i = 0; i < list.length; i += 1) list[i] = view[read](from + Math.floor(i / wide) * step + (i % wide) * bytes, true);
    return list;
  };
  const picture = (index) => {
    const { bufferView, mimeType } = info.images[info.textures[index].source], block = info.bufferViews[bufferView];
    return createImageBitmap(new Blob([new Uint8Array(file, start + (block.byteOffset ?? 0), block.byteLength)], { type: mimeType }), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
  };

  const skin = info.skins[0], bind = numbers(skin.inverseBindMatrices);
  const names = skin.joints.map((joint) => info.nodes[joint].name.replace(/_\d+$/, ""));
  const boneOf = names.map((name) => BONES.findIndex(([bone]) => bone === name) + 1);      // 0 is the body, it stays
  // Where a bone sits: the model stores the way back from there, which only has to be turned around.
  const spots = BONES.map(([bone]) => {
    const m = bind.subarray(names.indexOf(bone) * 16), scale = m[0] ** 2 + m[1] ** 2 + m[2] ** 2;
    return [0, 4, 8].map((c) => -(m[c] * m[12] + m[c + 1] * m[13] + m[c + 2] * m[14]) / scale);
  });

  const parts = [];
  for (const { primitives: [part] } of info.meshes) {
    const look = info.materials[part.material];
    if (look.alphaMode === "BLEND") continue;                  // a second skin that only shines, face.js has its own shine
    const { POSITION, NORMAL, TANGENT, TEXCOORD_0, JOINTS_0, WEIGHTS_0 } = part.attributes;
    const place = numbers(POSITION), all = numbers(part.indices), keep = [];
    for (let i = 0; i < all.length; i += 3) {
      const corners = [...all.subarray(i, i + 3)];
      if (corners.some((corner) => place[corner * 3 + 1] > FACE_CUT)) keep.push(...corners);
    }
    parts.push({ eyes: /eye/.test(look.name), index: new Uint16Array(keep), lists: [place, numbers(NORMAL), numbers(TANGENT), numbers(TEXCOORD_0), numbers(JOINTS_0).map((joint) => boneOf[joint]), numbers(WEIGHTS_0)] });
  }
  const main = info.materials.find((m) => m.alphaMode !== "BLEND"), lit = info.materials.find((m) => m.emissiveTexture);
  const pictures = await Promise.all([main.pbrMetallicRoughness.baseColorTexture, main.normalTexture, lit.emissiveTexture].map(({ index }) => picture(index)));
  return { spots, parts, pictures };
}

/* ---------- Moving the bones ---------- */

/** A turn around one place, then a shift. Column by column, as WebGL wants it. */
function bend([x, y, z], [a = 0, b = 0, c = 0] = [], [dx = 0, dy = 0, dz = 0] = []) {
  const [sa, ca, sb, cb, sc, cc] = [Math.sin(a), Math.cos(a), Math.sin(b), Math.cos(b), Math.sin(c), Math.cos(c)];
  const r = [cb * cc, cb * sc, -sb, sa * sb * cc - ca * sc, sa * sb * sc + ca * cc, sa * cb, ca * sb * cc + sa * sc, ca * sb * sc - sa * cc, ca * cb];
  const to = [0, 1, 2].map((i) => [x + dx, y + dy, z + dz][i] - r[i] * x - r[i + 3] * y - r[i + 6] * z);
  return [r[0], r[1], r[2], 0, r[3], r[4], r[5], 0, r[6], r[7], r[8], 0, ...to, 1];
}
const combine = (a, b) => a.map((_, i) => { const row = i % 4, column = i - row; return a[row] * b[column] + a[row + 4] * b[column + 1] + a[row + 8] * b[column + 2] + a[row + 12] * b[column + 3]; });

function pose(spots, now) {
  const { open, wide, round, blink } = now, turn = [-now.y, now.x, now.tilt];
  const lids = blink * 0.62 - 0.05 * open, cheek = wide * 0.006 - round * 0.009;
  const moves = [
    [turn.map((v) => v * 0.4)], [turn.map((v) => v * 0.6)], [[open * 0.34]],
    [[], [-round * 0.004, -wide * 0.001, round * 0.008]], [[], [round * 0.004, -wide * 0.001, round * 0.008]],
    [[], [-round * 0.004, open * 0.004 + wide * 0.002, round * 0.008]], [[], [round * 0.004, open * 0.004 + wide * 0.002, round * 0.008]],
    [[], [cheek, wide * 0.004 - open * 0.010, round * 0.004]], [[], [-cheek, wide * 0.004 - open * 0.010, round * 0.004]],
    [[-now.lookY, now.lookX]], [[-now.lookY, now.lookX]],
    [[lids]], [[lids]], [[-lids * 0.5]], [[-lids * 0.5]],
    [[], [0, -0.002 + now.brow * 0.005]], [[], [0, -0.002 + now.brow * 0.005]], [[], [0, now.brow * 0.003]], [[], [0, now.brow * 0.003]],
  ];
  const done = [bend([0, 0, 0])];
  BONES.forEach(([, carrier = 0], i) => done.push(combine(done[carrier], bend(spots[i], ...moves[i]))));
  return new Float32Array(done.flat());
}

/** Which shape the mouth makes: loud is open, sharp sounds are wide, dark sounds are round. */
function mouthShape(meter) {
  const wave = new Float32Array(meter.fftSize), bands = new Uint8Array(meter.frequencyBinCount);
  meter.getFloatTimeDomainData(wave);
  meter.getByteFrequencyData(bands);
  const loud = Math.sqrt(wave.reduce((sum, v) => sum + v * v, 0) / wave.length);
  const step = meter.context.sampleRate / meter.fftSize;
  const power = (from, to) => { let sum = 0, n = 0; for (let i = Math.max(1, Math.floor(from / step)); i <= to / step; i += 1) { sum += bands[i]; n += 1; } return sum / n / 255; };
  const dark = power(150, 700), clear = power(900, 2600), sharp = power(3500, 8000), all = dark + clear + sharp + 0.01;
  const hiss = Math.min(1, Math.max(0, sharp / all - 0.25) * 8);                      // "s" is said with closed teeth
  return {
    open: Math.min(1, Math.max(0, loud - 0.03) * 6.2) * (1 - 0.65 * hiss),
    wide: Math.min(1, Math.max(0, 0.455 - dark / all) * 14),
    round: Math.min(1, Math.max(0, dark / all - 0.465) * 13),
  };
}

/* ---------- Drawing ---------- */

/** Start the face on a canvas. `read(time)` gives { on, still, mouth }. False if this PC cannot draw it. */
async function startFace(canvas, file, read) {
  const { spots, parts, pictures } = await readModel(file);
  const gl = canvas.getContext("webgl2", { antialias: true, alpha: true, powerPreference: "low-power" });
  if (!gl) return false;
  const program = gl.createProgram();
  for (const [type, code] of [[gl.VERTEX_SHADER, FACE_POINT], [gl.FRAGMENT_SHADER, FACE_LIGHT]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, code);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(shader));
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return false;
  gl.useProgram(program);
  const spot = Object.fromEntries(["bones", "size", "paint", "bumps", "lights", "glow", "shown", "time", "eyes"].map((name) => [name, gl.getUniformLocation(program, name)]));
  ["paint", "bumps", "lights"].forEach((name, i) => {
    gl.uniform1i(spot[name], i);
    gl.activeTexture(gl.TEXTURE0 + i);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, pictures[i]);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    const sharp = gl.getExtension("EXT_texture_filter_anisotropic");
    if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, 4);
  });
  for (const part of parts) {
    part.shape = gl.createVertexArray();
    gl.bindVertexArray(part.shape);
    part.lists.forEach((list, i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, list, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i, [3, 3, 4, 2, 4, 4][i], gl.FLOAT, false, 0, 0);
    });
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, part.index, gl.STATIC_DRAW);
  }
  gl.enable(gl.DEPTH_TEST);

  const now = { shown: 0, open: 0, wide: 0, round: 0, glow: 0, x: 0, y: 0, tilt: 0, lookX: 0, lookY: 0, blink: 0, brow: 0 };
  let last = 0, nextBlink = 1800, blinkAt = -999, nextMove = 0, aim = { x: 0, y: 0, tilt: 0, brow: 0 }, eyes = { x: 0, y: 0 };

  function frame(time) {
    requestAnimationFrame(frame);
    const want = read(time);
    if (document.hidden || (!want.on && now.shown < 0.01)) {
      if (now.shown) { now.shown = 0; gl.clear(gl.COLOR_BUFFER_BIT); }
      last = time;
      return;
    }
    const step = Math.min((time - last) / 1000, 0.1);
    if (step < 1 / 48) return;
    last = time;
    const go = (name, to, speed) => { now[name] += (to - now[name]) * Math.min(1, step * speed); };
    go("shown", want.on ? 1 : 0, 7);
    for (const name of ["open", "wide", "round"]) go(name, want.mouth[name], want.mouth[name] > now[name] ? 34 : 26);
    go("glow", want.mouth.open, 8);
    if (!want.still) {
      if (time > nextMove) {                    // a small new gesture now and then
        aim = { x: (Math.random() - 0.5) * 0.75, y: (Math.random() - 0.45) * 0.22, tilt: (Math.random() - 0.5) * 0.16, brow: Math.random() };
        eyes = { x: -aim.x * 0.6 + (Math.random() - 0.5) * 0.2, y: (Math.random() - 0.5) * 0.15 };
        nextMove = time + 900 + Math.random() * 1700;
      }
      go("x", aim.x, 2.6); go("y", aim.y - now.open * 0.05, 4); go("tilt", aim.tilt, 2.2); go("brow", aim.brow, 6);
      go("lookX", eyes.x, 12); go("lookY", eyes.y, 12);
      if (time > nextBlink) { blinkAt = time; nextBlink = time + 2000 + Math.random() * 3500; }
      now.blink = Math.max(0, 1 - Math.abs(time - blinkAt - 95) / 95);
    }
    if (want.pose) Object.assign(now, want.pose);
    const fine = Math.min(devicePixelRatio, 1.5);
    const width = Math.round(canvas.clientWidth * fine), height = Math.round(canvas.clientHeight * fine);
    if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
    gl.viewport(0, 0, width, height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniform2f(spot.size, width, height);
    gl.uniformMatrix4fv(spot.bones, false, pose(spots, now));
    gl.uniform1f(spot.time, (time / 1000) % 3600);
    gl.uniform1f(spot.glow, now.glow);
    gl.uniform1f(spot.shown, now.shown);
    for (const { shape, index, eyes: own } of parts) {
      gl.uniform1i(spot.eyes, own);
      gl.bindVertexArray(shape);
      gl.drawElements(gl.TRIANGLES, index.length, gl.UNSIGNED_SHORT, 0);
    }
  }
  requestAnimationFrame(frame);
  return true;
}
