# ogori-geolib

On-chain point-in-polygon verification and versioned audit rule-sets for agri-food traceability.

Research artefact accompanying two manuscripts on field-evidence verification in the OGORI
traceability platform (Ogori Chain, PoA, `chainId 83333`). Everything here is reproducible: the
contracts compile from source, the benchmark script regenerates every number quoted in the papers,
and the field data it validates against is publicly readable on the OGORI block explorer.

## What is in here

| Path | Contents |
|---|---|
| `contracts/GeoLib.sol` | Fixed-point spherical geometry: haversine distance, Jordan ray-casting containment, point-to-segment distance |
| `contracts/LandRegistry.sol` | Write-once plot boundaries with per-plot distance thresholds, and in-transaction verification of a capture |
| `contracts/LensRegistry.sol` | Append-only anchor for versioned audit rule-set digests |
| `contracts/ContextRegistry.sol` | Log-only binding of an evidence record to its plot-version and algorithm-version digests |
| `test/benchmark.js` | Gas benchmark across polygon sizes, plus cross-validation against production field events |
| `test/context_benchmark.js` | Per-event on-chain grading gas, coupled and parameter-registry baselines, context-binding gas |
| `test/latency_client.mjs` | Client-side re-assessment timing (JavaScript reimplementation of the same algorithm) |
| `analysis/` | Public-chain audit of the three lot contracts; revision analyses (Python) |
| `data/` | Plot polygons, 44 field events read from the public lookup pages, chain audit, generated outputs |

The contracts are deliberately **not upgradeable**. A registered polygon cannot be mutated and the
verification logic that graded a historical event cannot be replaced after the fact, which is the
point: an evidence ledger whose grading rules can be swapped by its operator proves less than one
whose rules cannot.

## Reproducing the results

```bash
npm install
npx hardhat compile
npx hardhat run test/benchmark.js          # gas sweep + cross-validation, writes data/benchmark_results.json
npx hardhat run test/context_benchmark.js  # per-event grading gas, both baselines, context binding
node test/latency_client.mjs               # client-side timing (400 warm-up, 200 x 200 passes), writes data/latency_results.json
python3 analysis/chain_audit.py data/events_raw.csv data/chain_audit.json   # optional: re-reads the public chain
python3 analysis/plot_audit.py data/chain_audit.json data/plot_registrations.json   # optional: plot registrations
python3 analysis/chain_meta.py             # optional: sending accounts, node version
python3 analysis/revision_analyses.py      # threshold space, GNSS stability, intervals, Dak Lak context, cost model
```

`analysis/revision_analyses.py` needs Python 3.10+ with `numpy` and `matplotlib`; it writes
`data/phan_tich_v2.json` and the figures to `figures/`. `analysis/chain_audit.py` reads the public
JSON-RPC endpoint of the OGORI explorer (`https://explorer.ogori.one/api/eth-rpc`) and the public
metadata documents; it is optional because its output, `data/chain_audit.json`, is included. The same
applies to `plot_audit.py` and `chain_meta.py`, whose outputs are also included.

### Gas, measured

solc 0.8.19, optimizer enabled (200 runs), EVM target `paris`, Hardhat 2.22.15.

| Polygon vertices | `registerPlot` | `verifyEvidence` (inside) | `verifyEvidence` (outside) |
|---:|---:|---:|---:|
| 6 | 339,674 | 64,423 | 328,560 |
| 12 | 610,154 | 95,834 | 626,259 |
| 17 | 835,548 | 122,002 | 874,495 |
| 24 | 1,151,066 | 158,642 | 1,221,640 |

Cost grows linearly in the vertex count. The inside branch returns before the haversine loop runs,
which is why it costs four to eight times less than the outside branch. `LensRegistry` costs 100,957
gas to deploy and 24,518 gas per `publish`.

### Cross-validation against production

The library was run over the field events of three production lots and compared with the distances
the production platform computes off-chain in TypeScript:

| Lot | Events | Containment agreement | Mean abs. difference | Max |
|---|---:|---:|---:|---:|
| Ba Sao rice (17-vertex polygon) | 22 | 22/22 | 0.136 m | 1 m |
| NutriGreen processing (4-vertex) | 3 | 3/3 | 0.333 m | 1 m |
| **Combined** | **25** | **25/25** | **0.16 m** | **1 m** |

Sub-metre differences come from rounding in the fixed-point representation. They are two orders of
magnitude below consumer GPS error, so no event changes its label.

A third lot (Dak Lak nursery, 19 events) is excluded from the headline figure. Its plot was
reassigned mid-cycle, a supported operation for products that move between parcels, so two of its
events were originally graded against a boundary different from the one now on file. That
divergence is a finding in its own right and is discussed in the accompanying manuscripts.

## Changes in v1.1.0

- Fixed: `test/benchmark.js` resolved `data/` one directory too high and failed on a fresh clone.
- Fixed: `test/latency_client.mjs` had a quoting error and did not run; it now implements the
  timing design reported in the manuscript (400 warm-up passes, 200 samples of 200 passes) and
  writes its result, with runtime and CPU, to `data/latency_results.json`.
- Added: the NutriGreen plot polygon to `data/polygons.json` (read from the public lookup page);
  v1.0.x carried only its area, so the NutriGreen rows could not be recomputed from the archive.
- Added: `contracts/ContextRegistry.sol` and `test/context_benchmark.js` (context binding, per-event
  on-chain grading gas, coupled baseline that stores thresholds with each plot record).
- Added: `contracts/LensParamRegistry.sol`, a second baseline that keeps lens thresholds in on-chain
  storage, registers plots once and grades through a view function (adding a lens is one write).
- Added: `hardhat.london.config.js` and `data/hardfork_check.json`: the benchmark rerun under the
  London rules; only deployment gas differs. The default config now names its hardfork (cancun).
- Added: `analysis/chain_audit.py` with its output `data/chain_audit.json`, which checks every lot
  contract on the public chain, verifies that the anchored SHA-256 equals the hash of each off-chain
  metadata document, and maps the field events to their anchoring transactions. Events are matched
  on coordinates and capture minute, because some Dak Lak captures taken hours apart share
  identical coordinates (38 of 44 events match an anchored image).
- Added: `analysis/plot_audit.py` with its output `data/plot_registrations.json`, which retrieves the
  registration transaction of every plot referenced in the evidence documents, checks the SHA-256 of
  each registration document and stores the registered geometry next to the embedded one.
- Added: `analysis/chain_meta.py` with its output `data/chain_meta.json` (sending account of every
  anchoring transaction; node version from the block extra-data).
- Added: `analysis/revision_analyses.py`, which regenerates `data/phan_tich_v2.json` and
  `figures/fig3_threshold_space.png`, `figures/fig4_gnss_stability.png` from the files in `data/`.
  Its section `G3_algorithm1_registration_check` runs the plot-registration check of Algorithm 1
  (lines 10-12 of the revised manuscript) on every anchored event.
- Removed: an internal publishing note that was not part of the artefact.
- Unchanged: every number in `data/benchmark_results.json` is regenerated bit-for-bit.

## Design notes

Coordinates are signed degrees scaled by 1e7, giving roughly 1.11 cm resolution, which exceeds the
six-decimal precision that EU Regulation 2023/1115 requires.

Containment is decided in exact integer arithmetic on the scaled degree lattice using the sign of a
cross product, so no division or trigonometry enters the topological decision. Trigonometry appears
only in the distance computation, through truncated Taylor series in WAD fixed point.

The routines are exercised and validated for separations up to roughly 300 km at tropical latitudes.
The cosine series loses accuracy approaching the poles; a deployment at high latitude should swap in
an ellipsoidal formulation.

## Data provenance

The field events in `data/events_raw.csv` were read from the public OGORI lookup pages:

- Ba Sao rice lot — https://scan.ogori.vn/raw-product/600122/0xD3415B6246aa99cd6978C019583AbD5515d6D303
- NutriGreen processing lot — https://scan.ogori.vn/raw-product/600070/0x8334050Cdaecdddc926A16169e5e81533798306f
- Dak Lak nursery lot — https://scan.ogori.vn/raw-product/600067/0x5027faAC1fe6C9a448bFC35fE3242E365488cF9d

## Status

Research prototype. The OGORI production deployment currently performs the spatial classification
off-chain; the contracts here implement and measure the on-chain alternative. They have not been
audited and are not deployed to a production network.

## Citation

Manuscripts are under review. Please cite this repository until they appear.

## License

MIT — see `LICENSE`.
