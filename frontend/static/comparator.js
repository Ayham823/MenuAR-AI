const root = document.getElementById("p02-inspection");
const status = document.getElementById("p02-viewer-status");
const preview = document.getElementById("p02-input");
const canvas = document.getElementById("p02-mesh");
const base = `/api/v1/workspace/research/comparators/${root.dataset.job}`;
const options = {headers: {"X-Workspace-Context": root.dataset.context}, cache: "no-store"};
let imageURL;

async function get(role) {
  const response = await fetch(`${base}/${role}`, options);
  if (!response.ok) throw new Error("Artifact unavailable in this research scope.");
  return response;
}

function clear(reason) {
  if (imageURL) URL.revokeObjectURL(imageURL);
  imageURL = undefined;
  preview.removeAttribute("src");
  canvas.hidden = true;
  canvas.width = canvas.width;
  status.textContent = reason;
}

function unpack(data) {
  const bytes = new DataView(data);
  const jsonLength = bytes.getUint32(12, true);
  const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 20, jsonLength)));
  const primitive = doc.meshes[0].primitives[0];
  const start = 28 + jsonLength;
  function read(idx, dim) {
    const a = doc.accessors[idx], v = doc.bufferViews[a.bufferView];
    const format = {5121: [1, "getUint8"], 5123: [2, "getUint16"], 5125: [4, "getUint32"], 5126: [4, "getFloat32"]};
    const [size, method] = format[a.componentType];
    const stride = v.byteStride ?? dim * size;
    const offset = start + (v.byteOffset ?? 0) + (a.byteOffset ?? 0);
    return Array.from({length: a.count}, (_, i) =>
      Array.from({length: dim}, (_, j) => bytes[method](offset + i * stride + j * size, true))
    );
  }
  const positions = read(primitive.attributes.POSITION, 3);
  const ix = read(primitive.indices, 1);
  const n = primitive.attributes.COLOR_0;
  const colors = n === undefined ? null : read(n, doc.accessors[n].type === "VEC4" ? 4 : 3);
  const max = n === undefined ? 1 : ({5121: 255, 5123: 65535, 5126: 1}[doc.accessors[n].componentType] ?? 1);
  const bounds = [[Infinity, Infinity, Infinity], [-Infinity, -Infinity, -Infinity]];
  for (const p of positions) for (let j = 0; j < 3; ++j) {
    bounds[0][j] = Math.min(bounds[0][j], p[j]);
    bounds[1][j] = Math.max(bounds[1][j], p[j]);
  }
  const middle = bounds[0].map((v, j) => (v + bounds[1][j]) / 2);
  const span = Math.max(...bounds[0].map((v, j) => bounds[1][j] - v));
  const buffer = new Float32Array(ix.length * 6);
  ix.forEach(([v], i) => {
    buffer.set(positions[v].map((p, j) => (p - middle[j]) * 1.15 / span), i * 6);
    buffer.set(colors ? colors[v].slice(0, 3).map(c => c / max) : [0.24, 0.65, 0.76], i * 6 + 3);
  });
  return buffer;
}

function render(buffer) {
  const gl = canvas.getContext("webgl2");
  if (!gl) throw new Error("This device could not start the 3D preview.");
  const program = gl.createProgram();
  function shader(type, source) {
    const s = gl.createShader(type);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error("3D preview initialization failed.");
    gl.attachShader(program, s);
  }
  shader(gl.VERTEX_SHADER, `#version 300 es
    in vec3 p; in vec3 color; out vec3 vColor; out vec3 local;
    uniform vec2 orbit; uniform float aspect;
    void main() {
      float c=cos(orbit.x),s=sin(orbit.x),d=cos(orbit.y),t=sin(orbit.y);
      float x=p.x*c+p.z*s, z=-p.x*s+p.z*c;
      local=vec3(x, p.y*d-z*t, p.y*t+z*d);
      vColor=color;
      gl_Position=vec4(local.x/aspect, local.y, local.z*0.7, 1.0);
    }`);
  shader(gl.FRAGMENT_SHADER, `#version 300 es
    precision mediump float; in vec3 vColor; in vec3 local; out vec4 shade;
    void main(){
      vec3 n=normalize(cross(dFdx(local),dFdy(local)));
      shade=vec4(vColor*(0.78+0.22*abs(n.z)),1.0);
    }`);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("3D preview initialization failed.");
  gl.useProgram(program);
  gl.enable(gl.DEPTH_TEST);
  gl.clearColor(0.10, 0.15, 0.19, 1);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, buffer, gl.STATIC_DRAW);
  for (const [name, offset] of [["p", 0], ["color", 12]]) {
    const attribute = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(attribute);
    gl.vertexAttribPointer(attribute, 3, gl.FLOAT, false, 24, offset);
  }
  const orbit = gl.getUniformLocation(program, "orbit");
  gl.uniform1f(gl.getUniformLocation(program, "aspect"), canvas.width / canvas.height);
  let x = 0.25, y = -0.18, pointer = null;
  function draw() {
    gl.uniform2f(orbit, x, y);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, buffer.length / 6);
  }
  canvas.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
    event.preventDefault();
    if (event.key === "ArrowLeft") x -= 0.14;
    if (event.key === "ArrowRight") x += 0.14;
    if (event.key === "ArrowUp") y -= 0.14;
    if (event.key === "ArrowDown") y += 0.14;
    draw();
  });
  canvas.addEventListener("pointerdown", (e) => {
    pointer = [e.clientX, e.clientY];
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!pointer) return;
    x += (e.clientX - pointer[0]) * 0.012;
    y += (e.clientY - pointer[1]) * 0.012;
    pointer = [e.clientX, e.clientY];
    draw();
  });
  for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
    canvas.addEventListener(event, () => { pointer = null; });
  }
  draw();
}

try {
  const [input, mesh] = await Promise.all([get("input"), get("mesh")]);
  const bytes = unpack(await mesh.arrayBuffer());
  const original = await input.blob();
  await get("status");
  imageURL = URL.createObjectURL(original);
  preview.src = imageURL;
  render(bytes);
  status.textContent = "Validated 3D asset loaded.";
  window.addEventListener("focus", () => get("status").catch((error) => clear(error.message)));
  window.addEventListener("pagehide", () => clear("Reload to verify comparator access."), {once: true});
} catch (error) {
  clear(error.message);
}
