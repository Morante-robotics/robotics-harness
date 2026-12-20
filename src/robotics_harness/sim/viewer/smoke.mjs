// Smoke test of the live viewer's physics, no browser: `node smoke.mjs DIST` (DIST: the folder `rh viewer` wrote;
// `rh viewer --smoke` runs it). Loads DIST/mujoco.js and the model from disk exactly as the page does (FS.writeFile of
// the XML and its meshes), then checks
//   1. viewer.json's geoms are the model's visual mesh geoms and its warning anchors name real bodies,
//   2. the walk viewer.json's selftest recorded in Python's MuJoCo comes out the same in the browser's engine,
//   3. the crank table's poses satisfy the model's constraints,
//   4. a 1 N push for 0.5 s through xfrc_applied moves the chassis, and slides it further on a lower friction.
// Old node (14, 15): mujoco.js uses syntax and a wasm feature those lack, so it is loaded through a patched copy and
// the script restarts itself with --experimental-wasm-bigint. Node 18+ needs neither.
import fs from "fs";
import os from "os";
import path from "path";
import { fileURLToPath, pathToFileURL } from "url";
import { spawnSync } from "child_process";
import { performance as perf } from "perf_hooks";

if (typeof globalThis.performance === "undefined") globalThis.performance = perf;     // node < 16

const major = +process.versions.node.split(".")[0];
if (major < 16 && !process.execArgv.includes("--experimental-wasm-bigint")) {
  const r = spawnSync(process.execPath, ["--experimental-wasm-bigint", fileURLToPath(import.meta.url), ...process.argv.slice(2)], { stdio: "inherit" });
  process.exit(r.status === null ? 1 : r.status);
}

if (!process.argv[2]) { console.error("usage: node smoke.mjs DIST"); process.exit(2); }
const DIST = path.resolve(process.argv[2]);
let failed = 0;
const check = (ok, msg) => { console.log(`${ok ? "PASS" : "FAIL"}  ${msg}`); if (!ok) failed++; };

// ---- load MuJoCo (patched copy for old node)
let src = fs.readFileSync(path.join(DIST, "mujoco.js"), "utf8");
if (major < 16) {
  src = src.replace(/([\w.$\[\]']+) (\?\?|\|\||&&)= /g, "$1 = $1 $2 ").replace("numericVersion < 160000", "numericVersion < 140000");
}
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "mj-smoke-"));
fs.writeFileSync(path.join(tmp, "mujoco.mjs"), src);
fs.copyFileSync(path.join(DIST, "mujoco.wasm"), path.join(tmp, "mujoco.wasm"));
const loadMujoco = (await import(pathToFileURL(path.join(tmp, "mujoco.mjs")).href)).default;
const mujoco = await loadMujoco();
fs.rmSync(tmp, { recursive: true, force: true });

// ---- the model into FS, as the page does
const xml = fs.readFileSync(path.join(DIST, "robot.xml"), "utf8");
const meta = JSON.parse(fs.readFileSync(path.join(DIST, "viewer.json"), "utf8"));
const files = [...new Set([...xml.matchAll(/file="([^"]+)"/g)].map((m) => m[1]))];
const mk = (p) => { try { mujoco.FS.mkdir(p); } catch (e) { /* exists */ } };
mk("/m");
for (const f of files) { let p = "/m"; for (const d of f.split("/").slice(0, -1)) { p += "/" + d; mk(p); } }
mujoco.FS.writeFile("/m/robot.xml", xml);
for (const f of files) mujoco.FS.writeFile("/m/" + f, new Uint8Array(fs.readFileSync(path.join(DIST, f))));
const model = mujoco.MjModel.from_xml_path("/m/robot.xml");
const data = new mujoco.MjData(model);
const OBJ = mujoco.mjtObj;
const nameId = (t, n) => mujoco.mj_name2id(model, t.value, n);
const reset = () => { mujoco.mj_resetDataKeyframe(model, data, meta.motor.keyframe); data.xfrc_applied.fill(0); mujoco.mj_forward(model, data); };
const run = (secs, onStep) => { const n = Math.round(secs / model.opt.timestep); for (let i = 0; i < n; i++) { if (onStep) onStep(i); mujoco.mj_step(model, data); } };
console.log(`model: ${model.nbody} bodies, ${model.ngeom} geoms, timestep ${model.opt.timestep} s, ${files.length} mesh files`);

// ---- 1. viewer.json against the model
const vis = []; for (let g = 0; g < model.ngeom; g++) if (model.geom_group[g] === 1) vis.push(mujoco.mj_id2name(model, OBJ.mjOBJ_GEOM.value, g));
const allMesh = vis.every((_, i) => true) && [...Array(model.ngeom).keys()].filter((g) => model.geom_group[g] === 1).every((g) => model.geom_type[g] === 7);
check(allMesh && vis.length === meta.geoms.length && vis.every((n, i) => n === meta.geoms[i].geom), `viewer.json lists the model's ${vis.length} visual mesh geoms, in order`);
const anchors = meta.warnings.flatMap((w) => w.anchors || []);
check(anchors.every((a) => nameId(OBJ.mjOBJ_BODY, a.body) > 0), `${anchors.length} warning anchors name real bodies`);
check(nameId(OBJ.mjOBJ_GEOM, meta.floor.geom) >= 0 && nameId(OBJ.mjOBJ_JOINT, meta.motor.joint) >= 0, "floor geom and motor joint exist");

// ---- 2. the selftest walk: the browser's engine against Python's
const st = meta.selftest, FWD = meta.forward;
reset(); const s0 = [data.qpos[0], data.qpos[1]]; data.ctrl[0] = 1; run(st.seconds);
const fwd = ((data.qpos[0] - s0[0]) * FWD[0] + (data.qpos[1] - s0[1]) * FWD[1]) * 1000;
const tol = Math.max(2, 0.03 * Math.abs(st.forward_mm));
check(Math.abs(fwd - st.forward_mm) <= tol, `${st.seconds} s at ctrl 1: forward ${fwd.toFixed(1)} mm, Python's MuJoCo ${st.forward_mm} (± ${tol.toFixed(1)})`);
const crank = data.qpos[meta.crank.qpos_first + meta.crank.joints.indexOf(meta.crank.first)];
check(Math.abs(crank - st.crank_rad) <= Math.max(0.05, 0.03 * Math.abs(st.crank_rad)), `crank turned ${crank.toFixed(3)} rad, Python's ${st.crank_rad}`);

// ---- 3. the crank table's poses hold the model's constraints
for (const k of [0, 90, 180, 270]) {
  reset(); const q = data.qpos; q.set(meta.crank.base_qpos, 0); q.set(meta.crank.q[k], meta.crank.qpos_first); data.qvel.fill(0); mujoco.mj_forward(model, data);
  const efc = data.efc_pos ? Math.max(0, ...Array.from(data.efc_pos).slice(0, data.ne ?? undefined).map(Math.abs)) : 0;
  check(efc < 1e-3, `crank ${k}°: largest equality residual ${efc.toExponential(1)} m`);
}

// ---- 3. a 1 N push for 0.5 s on the chassis, motor off, against the same without it
const chassis = nameId(OBJ.mjOBJ_BODY, "chassis");
const settle = () => { reset(); data.ctrl[0] = 0; run(0.3); return data.qpos[0]; };
let x0 = settle(); run(0.5); const drift = data.qpos[0] - x0;
x0 = settle(); run(0.5, () => { const f = data.xfrc_applied; f[chassis * 6] = 1.0; });
const moved = (data.qpos[0] - x0) - drift; data.xfrc_applied.fill(0);
check(moved > 0.0002, `1 N push on the chassis for 0.5 s (motor off): moved ${(moved * 1000).toFixed(2)} mm more than without it`);

// ---- floor friction, set the way the page sets it (the floor and every contact geom): a 1 N push slides the robot further on glass than on wood
// (the gait itself hardly depends on μ: the legs are driven by the crank, not by grip; 4 s on glass is ~2 mm short of wood)
const fr = model.geom_friction, contact = []; for (let g = 0; g < model.ngeom; g++) if (model.geom_contype[g] === 2 || g === nameId(OBJ.mjOBJ_GEOM, meta.floor.geom)) contact.push(g);
const was = contact.map((g) => fr[g * 3]);
const pushOn = (mu) => { for (const g of contact) fr[g * 3] = mu; const x = settle(); run(0.5, () => { data.xfrc_applied[chassis * 6] = 1.0; }); const r = data.qpos[0] - x; data.xfrc_applied.fill(0); return r; };
const onWood = pushOn(was[0]), onGlass = pushOn(0.2);
contact.forEach((g, i) => { fr[g * 3] = was[i]; });
check(onGlass > onWood + 0.001, `1 N push for 0.5 s: ${(onWood * 1000).toFixed(1)} mm on wood (μ ${was[0]}), ${(onGlass * 1000).toFixed(1)} mm on glass (μ 0.2, ${contact.length} geoms)`);

data.delete(); model.delete();
console.log(failed ? `${failed} check(s) FAILED` : "all checks passed");
process.exit(failed ? 1 : 0);
