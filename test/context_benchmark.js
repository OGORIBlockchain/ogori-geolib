// Revision analyses (v1.1.0):
//  (1) per-event on-chain grading gas on the 25 real stable-boundary events,
//  (2) cost of adding one lens under a hardcoded on-chain baseline vs Audit-Lens,
//  (3) cost of binding each event to its plot version and algorithm version,
//  (4) a second baseline: lens thresholds in on-chain storage, plots registered once, view grading.
// Run: npx hardhat run test/context_benchmark.js   (writes data/context_results.json)
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const hre = require("hardhat");

const DATA = path.join(__dirname, "..", "data");
const E7 = 1e7;
const toE7 = (deg) => BigInt(Math.round(deg * E7));
const ringToPoints = (verts) => {
  const v = verts.slice();
  const f = v[0], l = v[v.length - 1];
  if (f[0] === l[0] && f[1] === l[1]) v.pop();
  return v.map(([lon, lat]) => ({ lat: toE7(lat), lon: toE7(lon) }));
};
// Canonical plot digest: SHA-256 over "lon,lat;" pairs at 1e-7 degree, open ring, file order.
const plotDigest = (verts) => {
  const pts = ringToPoints(verts).map((p) => `${p.lon},${p.lat}`).join(";");
  return "0x" + crypto.createHash("sha256").update(pts).digest("hex");
};
const sha256File = (p) => "0x" + crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");

function readEvents() {
  const csv = fs.readFileSync(path.join(DATA, "events_raw.csv"), "utf8").trim().split("\n");
  const head = csv[0].split(",");
  return csv.slice(1).map((line) => {
    const cols = line.split(",");
    const row = {};
    head.forEach((h, i) => (row[h] = cols[i]));
    return row;
  });
}

async function gasOf(txPromise) {
  const tx = await txPromise;
  const rc = await tx.wait();
  return Number(rc.gasUsed);
}

async function main() {
  const polys = JSON.parse(fs.readFileSync(path.join(DATA, "polygons.json"), "utf8"));
  const events = readEvents();
  const id = (s) => hre.ethers.keccak256(hre.ethers.toUtf8Bytes(s));
  const out = { lenses: {}, perEvent: [], baseline: {}, context: {}, digests: {} };

  const Land = await hre.ethers.getContractFactory("LandRegistry");
  const land = await Land.deploy();
  await land.waitForDeployment();
  out.baseline.landRegistryDeployGas = Number(
    (await hre.ethers.provider.getTransactionReceipt(land.deploymentTransaction().hash)).gasUsed
  );

  const lenses = { "producer-v1": [50, 100], "eudr-v1": [30, 80], "cb-v1": [20, 50] };
  const stable = ["BaSao", "NutriGreen"];

  // (1)+(2): for each lens, register each stable lot under that lens's thresholds and grade every event on-chain
  for (const [lens, [g, y]] of Object.entries(lenses)) {
    let register = 0, grade = 0;
    for (const lot of stable) {
      const pid = id(`${lens}/${lot}`);
      register += await gasOf(land.registerPlot(pid, ringToPoints(polys[lot].vertices), g, y));
      for (const ev of events.filter((e) => e.lot === lot)) {
        const media = id(`${ev.lot}-${ev.event_no}`);
        const gas = await gasOf(land.verifyEvidence(pid, media, toE7(+ev.lat), toE7(+ev.lon)));
        const [inside, dist, tier] = await land.locate(pid, toE7(+ev.lat), toE7(+ev.lon));
        grade += gas;
        out.perEvent.push({ lens, lot, event: +ev.event_no, gas, inside, distanceMetres: Number(dist), tier: Number(tier) });
      }
    }
    out.lenses[lens] = { thresholds: [g, y], registerGas: register, gradeGas: grade, total: register + grade };
  }

  // Audit-Lens: one publish per lens version
  const Lens = await hre.ethers.getContractFactory("LensRegistry");
  const lensReg = await Lens.deploy();
  await lensReg.waitForDeployment();
  out.baseline.lensRegistryDeployGas = Number(
    (await hre.ethers.provider.getTransactionReceipt(lensReg.deploymentTransaction().hash)).gasUsed
  );
  out.baseline.publishGas = await gasOf(lensReg.publish(id("cb-v1"), id("digest-placeholder")));

  // (4) on-chain lens parameters, plots registered once (reuse the producer-v1 plot records),
  //     grading through a view function: adding a lens is one storage write.
  const Param = await hre.ethers.getContractFactory("LensParamRegistry");
  const param = await Param.deploy();
  await param.waitForDeployment();
  out.paramBaseline = {
    deployGas: Number((await hre.ethers.provider.getTransactionReceipt(param.deploymentTransaction().hash)).gasUsed),
    setLensGas: {}, labelsMatchCoupledBaseline: true,
  };
  for (const [lens, [g, y]] of Object.entries(lenses)) {
    out.paramBaseline.setLensGas[lens] = await gasOf(param.setLens(id(lens), g, y));
    for (const lot of stable) {
      const pid = id(`producer-v1/${lot}`);
      for (const ev of events.filter((e) => e.lot === lot)) {
        const [, tier] = await param.grade(await land.getAddress(), pid, id(lens), toE7(+ev.lat), toE7(+ev.lon));
        const ref = out.perEvent.find((r) => r.lens === lens && r.lot === lot && r.event === +ev.event_no);
        if (Number(tier) !== ref.tier) out.paramBaseline.labelsMatchCoupledBaseline = false;
      }
    }
  }
  out.paramBaseline.hardhatHardfork = hre.network.config.hardfork;

  // (3) context binding
  const Ctx = await hre.ethers.getContractFactory("ContextRegistry");
  const ctx = await Ctx.deploy();
  await ctx.waitForDeployment();
  out.context.deployGas = Number(
    (await hre.ethers.provider.getTransactionReceipt(ctx.deploymentTransaction().hash)).gasUsed
  );
  const algo = sha256File(path.join(__dirname, "..", "contracts", "GeoLib.sol"));
  out.digests.algorithm_GeoLib_sol = algo;
  out.digests.plots = {
    BaSao: plotDigest(polys.BaSao.vertices),
    NutriGreen: plotDigest(polys.NutriGreen.vertices),
    DakLak_current: plotDigest(polys.DakLak.vertices),
    DakLak_previous: plotDigest(polys.DakLak.previous_parcel.vertices),
  };
  out.context.publishPlotVersionGas = await gasOf(ctx.publishPlotVersion(id("DakLak"), out.digests.plots.DakLak_current));
  const dak = events.filter((e) => e.lot === "DakLak");
  const bindGas = [];
  for (const ev of dak) {
    const prev = polys.DakLak.previous_parcel.used_by_event_no.includes(+ev.event_no);
    const pd = prev ? out.digests.plots.DakLak_previous : out.digests.plots.DakLak_current;
    bindGas.push(await gasOf(ctx.bind(id(`${ev.lot}-${ev.event_no}`), pd, algo)));
  }
  out.context.bindGasPerEvent = { min: Math.min(...bindGas), max: Math.max(...bindGas), n: bindGas.length };
  for (const n of [1, 10, 25, 100]) {
    const hashes = Array.from({ length: n }, (_, i) => id(`ev-${n}-${i}`));
    out.context[`bindBatch_${n}`] = await gasOf(ctx.bindBatch(hashes, out.digests.plots.BaSao, algo));
  }

  fs.writeFileSync(path.join(DATA, "context_results.json"), JSON.stringify(out, null, 1));
  console.log(JSON.stringify({ lenses: out.lenses, baseline: out.baseline, paramBaseline: out.paramBaseline, context: out.context }, null, 1));
}

main().catch((e) => { console.error(e); process.exit(1); });
