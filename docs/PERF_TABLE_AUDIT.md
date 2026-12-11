# Performance-table audit against this fork (final)

Source: `Strata_Performance_Optimization_Table.xlsx` (76 rows), audited row by row against this fork's
`engine/src`, `engine/include`, `terminal/`, `app/host/`. The gate: a row is **KEPT** when its hook exists in
this codebase AND its measured effect targets this stack — Qwen4-35B-A3B **GSQ-RCO IQ3_XXS** on a GTX 1060 6 GB
(sm_61, DP4A full-rate, FP16 1/64) + Ryzen 5 5600X + 32 GB DDR4, resident VRAM+RAM hybrid, Strata GUI (Windows,
CUDA 12 engine). A row is **SKIPPED** when the hook is absent, the target is another OS/hardware, or the effect is
unmeasured on this stack; **PORTED** rows are the ones this branch changed code for.

Every kept item is wired to auto-apply for this build only, and the state is visible and changeable in the GUI
(Expert settings' speed switches) and in the Terminal — no silent overrides, no stale toggles.

## What this branch implements

### 1. Model-scoped auto-apply for the GSQ-RCO-IQ3_XXS build (the run config setup writes)

* **Run config `env`** — `qwen4_family.py` `GGUF_QUANTS["GSQ-RCO-IQ3_XXS"]["run_env"]`, applied by
  `setup.py install_qwen4_gguf` (a re-setup writes them again after the person turns a switch off; a value the
  person set by hand wins, `carry_over`'s RUN_ENV_KEYS rule):
  `STRATA_EXCHANGE_ROTATE=1` (A1), `STRATA_KQ256=1` (A3/E4), `STRATA_CACHE_MESSAGE_BOUNDARY=1` (D1),
  `STRATA_KV_PREFETCH=1` (C2), `STRATA_TINY_CACHE=1` (A7), `STRATA_CKPT_ASYNC=1` (D4),
  `STRATA_FILE_RELEASE=1` (G4, the Windows trim) — the seven bit-exact / answer-preserving entries, shown as
  the GUI switch **"Faster answers on GSQ-RCO IQ3_XXS"** (`gsq_hybrid_speed`).
* **The KVA pair** — `qwen4_family.gsq_kva_env` (C4), written by the same setup path into this build's config
  only, shown as the GUI switch **"Faster long prompts on GSQ-RCO IQ3_XXS"** (`gsq_long_prompts`):
  `STRATA_KVA=1` + `STRATA_KVA_ANY_MODEL=1`. It changes answers (the documented KL ~0.018-0.020 nats), which is
  why it rides its own switch the way the engine's other answer-changing opt-ins do.
* **Launch arguments** — `qwen4_family.gguf_engine_args(..., model=...)`, for this build on a CUDA build only:
  `--spec-min-p 0.25` (E2, the pack README's own value; the family 0.5 stays for every other quant),
  `--kv k8v4` + `--kv-grow` (D6/D8: the pack's own 132K recipe; the generic int8 + streamed `--kv-resident`
  path is untouched for the other quants), `--prefill auto` (C3/C10: auto sizes the chunk to the free VRAM at
  read time), `--prefill-head-alias --short-read 0 --vram-reserve-mib 960` (C1, with the alias doc's mandatory
  960 MiB floor from issue #4098; the person's own reserve and the app's reserve card win over it),
  `--adapt-async 1` (A2) and `--prompt-cache-tail` (D2).
* **Reasoning defaults** — `qwen4_family.gsq_effort_default` ("low", E6, riding `qwen4_effort`'s fallback where
  the person's `--effort` / `--thinking` wins) and `qwen4_family.gsq_reasoning_defaults`
  (`reasoning_budget_tokens: 768`, E7, written by `setup.write_setup_config` only when neither the person nor
  the app set a value — the app's "Thinking token budget" field edits the same key, so GUI and file agree).

### 2. Card-scoped engine defaults (nv_defaults.cpp, the fork's sm_61 table)

`engine/src/core/nv_defaults.cpp`, `mj == 6 && mn == 1`, on by default with the whole table's own off switches
(`STRATA_SM61_PERF=0`, `STRATA_DEFAULTS=026`, and each entry's own `=0`; a value the person set always wins):

`STRATA_DENSE_F32=1` (B8), `STRATA_IQ_STAGE_TABLES=1` (B9), `STRATA_PATTN_SM60=1` (B10), `STRATA_DOWN_WS=1`
(B11) — the four OLDER_GPUS.md compute-capability-6.x opt-ins; plus `STRATA_MMQ_KQ=1` (B1: the K-quant rows of
this mixed-precision pack read through llama.cpp's DP4A MMQ matmuls instead of the FP16 route at this class's
1/64 FP16 rate — the same default the engine already gives sm_80+, with the same `STRATA_MMQ_KQ=0` way back),
`STRATA_EXPDEC=1` (B14, bit-identical output) and `STRATA_QSA_ROWS=1` (C5, bit-exact, +3.2% decode at 131K).

`engine/src/core/nv_defaults_test.cpp` pins the table (7 entries, the off switches, a person-set MMQ_KQ kept).

### 3. The CUDA-13-only row, ported to CUDA 12.8 as asked

`engine/include/strata/core/dma_batch.hpp` — the `STRATA_DMA_BATCH` (F12) gate moves from
`CUDART_VERSION >= 13000` to **`>= 12080`**: `cudaMemcpyBatchAsync` itself arrived in CUDA 12.8, so a Pascal card
on the last sm_61-capable toolkit can run the batched submission (one interrupt for a group of expert uploads
under WDDM instead of one each). Mode 2's overlap hint keeps its own CUDA 13.4 gate. The default stays mode 0
until a measured win turns it on (the engine's own comment), so the way to try it on this box is
`--pcie-mode dma` + `STRATA_DMA_BATCH=1` (A10, BATCHED_DMA.md's documented pair) — see "Kept as opt-in" below.

## Kept — wired in this branch (with where)

| Row(s) | What | Where |
| --- | --- | --- |
| A1, A3/E4, C2, D1, A7, D4, G4 | the run_env row above (7 bit-exact entries) | `qwen4_family.py` + `setup.py` + the `gsq_hybrid_speed` switch |
| C4 | the KVA pair for this build | `qwen4_family.gsq_kva_env` + `setup.py` + the `gsq_long_prompts` switch |
| A2, C1, C3/C10, D2, D6(k8v4), D8, E1(spec 3), E2(0.25) | the launch recipe of `gguf_engine_args(model=...)` | `qwen4_family.py`, `setup.py` |
| B1, B8, B9, B10, B11, B14, C5 | the sm_61 engine defaults table | `engine/src/core/nv_defaults.cpp` + its test |
| A10/F12 | DMA batch submission ported to CUDA 12.8 | `engine/include/strata/core/dma_batch.hpp` |
| E6, E7 | reasoning effort low + thinking budget 768 for this build | `qwen4_family.py` (`gsq_effort_default`, `gsq_reasoning_defaults`), `setup.py` |
| D7 | KV streaming for a small card | **already automatic upstream**: `kv_resident_args` writes `--kv-resident 8192` at 132K on this 6 GB card for every other GGUF quant; this build's recipe takes `--kv-grow` instead (the pack's own verified pair — the two cannot hold together) |
| D3 | prompt-cache root/every | **already engine defaults** (`prompt_cache_root=2048`, `prompt_cache_every=16384`), so nothing to write |
| E1 (mtp-rt), E3 (PLE drafting), E5 (parallel 1), H2 | already the repo's own behavior for this build | `setup.py` `install_qwen4_gguf` (the in-file drafter), the engine's suffix drafter, serve's default |
| F1, F2, F3, F4 | profiling / calibration / measurement discipline — tooling that exists and is run by hand, not auto-applied | `--dump-routing` + `make_profile.py --reorder`, `--calibrate` (the GUI's Tune), `STRATA_DECODE_TIMING`/`STRATA_VERIFY_PROFILE`, `BENCHMARK_PROTOCOL.md` |

## Kept as opt-in, not auto-applied (no measured win on this stack yet)

| Row(s) | What | Why not auto-applied |
| --- | --- | --- |
| A4, A5, A6, F2 | `--pcie-frac`, `--pool-workers`, `--adapt-every`/`--adapt-swaps`/`--adapt-decay` | per-PC calibration knobs: `--calibrate` (the app's Tune tab) measures and keeps the winners; hard-coding guesses would be the placebo the benchmark protocol exists to stop |
| A8 | `STRATA_RAM_ADAPT` | needs the `--adapt-every` machinery measured first (docs' own rule); a one-line env once the A/B says it pays |
| A10 | `--pcie-mode dma` | "Test on your box" in the table's own words; with the 12.8 port above, `--pcie-mode dma` + `STRATA_DMA_BATCH=1` is the A/B to run |
| B12, B13 | `STRATA_ATTN_PRE75`, `STRATA_I8_PASCAL_GRID` / `STRATA_EXP_MODE` | present in the engine (qsa_decode_attn.cu, iq_kernels.cu) but unmeasured on sm_61 — flagged, not defaulted |
| C11 | `--no-prefill-borrow` | the anti-flag: verified the fork's launch never writes it (-46% prefill measured upstream) |
| E8, E9 | `/no_think` per-turn soft switch, sampling 0.6/0.95/20 | request-level discipline (the app's sampling card exists; E8 is a prompt the person sends) |

## Skipped, with the reason

* **A9, A11, A13, B2, B3, B4, B5, B6, B17** — external kernel ports (PreScope prefetch, io_uring streaming,
  the P100/sm61-optimizations/turbo3 kernel families). Each is a multi-week kernel-effort measured on the
  *opposite* fast path (P100 FP16-math kernels run at 1/64 rate on this DP4A card) or on hardware this box is
  not; they are the fork's next-tier work, not a single-pass item. The table's own notes say the same
  (A11: "park this port unless blob-reads-from-file appears in the log").
* **A12** — the settings-register overlap sweep: individually-small, unmeasured vars; only sweep documented
  ones one at a time (not auto-applied).
* **B7** — the MMVQ IL table for sm_61 needs a benchmark harness on the card; no hook ships one.
* **B15** — the CUDA 12 engine itself: this box already builds it with
  `-DSTRATA_EXPERIMENTAL_SM60=ON -DCMAKE_CUDA_ARCHITECTURES=61` (a prerequisite, not a row to wire).
* **B16, G1, G2, G5, G6** — OS/host actions (clock locks, large pages, Task Scheduler, closing RAM hogs, power
  plan): Windows setup steps the person runs once, not engine code; documented in the launch recipe.
* **C6** — `STRATA_PROMPT_DIRECT` is Linux-only in the docs and this box runs the experts resident in RAM
  (the SSD tier only matters at startup); a no-op here.
* **C7, C9, C12** — measured A/Bs or OS choices already settled: the pack's k8v4 is the verified default (the
  fork writes it); the PLE shard stays file-backed (the 2080-Ti deep-dive measured no difference with
  `--ple-io ram` on NVMe); Windows NTFS is fine (the btrfs rule is a Linux one).
* **D5, D9, E5, H1, I1, I2, I3** — app-side harness discipline, RoPE experiments past native context,
  hardware purchases, and the storage sanity row: not code, not this box's actions.

## The launch recipe the fork writes for this build (what the installer's first run gets)

`strata --pack pack_gsq_rco --native trunk40_gsq_rco.gguf --native-dense-gguf trunk40_gsq_rco.gguf
--ple-gguf Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00002-of-00002.gguf --expert-cache auto --expert-profile
expert-profile-40x256.bin --prefill auto --vram-reserve-mib 960 --kv k8v4 --mtp <mtp-rt> --spec 3
--spec-min-p 0.25 --prefill-head-alias --short-read 0 --max-context 131072 --kv-grow --adapt-async 1
--prompt-cache-tail --serve`, with the environment of the two switches above, `reasoning_effort` low and
`reasoning_budget_tokens` 768 — the pack README's own verified command, the optimization table's verified
launch recipe, and the audited rows above, in one place.

## Tests of this branch

* `engine/src/core/nv_defaults_test.cpp` — the sm_61 table, its off switches, a person-set `STRATA_MMQ_KQ`
  (runs: `g++ ... nv_defaults_test.cpp nv_defaults.cpp`).
* `engine/include/strata/core/dma_batch.hpp` — compile- and run-checked on the CUDA 12.8 version definition.
* `terminal/tests/terminal/test_gsq_launch_recipe.py` — the row, the env pair, the recipe flags, the
  untouched generic path, the serve-side spec-min-p.
* `terminal/tests/terminal/test_speed_switches.py` — the fork's two switches in the Terminal's contract,
  where they apply, their On/Off round-trip.
* `app/host/tests/policy-generated.test.mjs`, `app/host/tests/speed-switches.test.mjs` — the app side of the
  same, including the ten catalog languages of the two new labels and hints.
