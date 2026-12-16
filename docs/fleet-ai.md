# Fleet AI - the plan, the model zoo and how to operate it

*Moved here from the top-level [README](../README.md) on 2026-12-16, when the README became a showcase page. The text is carried over from the README, with its links adjusted to this folder; notes marked **Since this was written** or **Correction** were added on that date and say what the code has since changed, with a link to where.*

The engine's own documentation starts at
[`retro-infer/README.md`](../retro-infer/README.md); the milestone-by-milestone
acceptance results are in [roadmap-fleet-ai.md](roadmap-fleet-ai.md).

## Fleet AI — training and inference on vintage hardware (contributors welcome)

The fleet is a rack of 1998–2004 machines with real period accelerators (3dfx
Voodoo 3/4/5, GeForce 2/3/4) already wired for remote control and already
carrying an **open, self-built graphics stack** we can bend to non-graphics ends.
The next arc for this project: **train and run real machine-learning models on
that hardware** — a spread from gradient-boosted trees to CNNs to a tiny
transformer — using the period GPUs as compute units and the **retro agent as
the cross-machine transport**, turning the fleet into a tiny distributed ML
cluster. *"A language model, generated one token at a time, on a Pentium II with
a Voodoo doing the matrix math — trained on the whole fleet at once."*

Everything here is **custom code** — none of these machines can run PyTorch,
CUDA, scikit-learn, or even a modern libc. That constraint is the point: it's an
interesting systems problem and every layer stays hackable. **Most of this is
now implemented and fleet-verified** — the engine lives in
[`retro-infer/`](../retro-infer), highlights include bit-exact int8 LeNet-5
inference on real P3/Athlon boxes, on-device MNIST training to ≥96%, exact
XNOR GEMM + BNN CIFAR-10 inference on a real Voodoo5, bit-identical 2-node
data-parallel training, and distributed GBDT — see the status table in
[`docs/roadmap-fleet-ai.md`](roadmap-fleet-ai.md) for the
milestone-by-milestone acceptance results and what's still open.


### Operating it — the engine is **opt-in**

`retro-infer.exe` must **not** run by default: on single-core vintage boxes it
steals CPU from games and skews benchmarks. Since agent **v1.17.0** it is gated
behind a persisted flag and stays off until you ask for it:

| Action | How |
|---|---|
| Enable (sets the flag + starts the engine) | `AI_ENABLE` — over chat, `mcp__retro__retro_command` with `command=AI_ENABLE` |
| Disable (clears the flag + kills the engine) | `AI_DISABLE` |
| Health-check the fleet's AI stack | the `fleet-ai-diagnose` skill |
| Live dashboard (ops/sec, loss, per-node state) | `scripts/retro_infer_console.py`, or the `fleet-ai-monitor` skill |
| Run distributed training / inference | the `fleet-ai-train` skill |

The flag lives at `HKLM\Software\RetroAgent\AIEngine` (REG_DWORD; absent or 0
means disabled). Any AI command returns an error while the engine is off.
Benchmarking quiesces it automatically — the `driver-bench` skill issues
`AI_DISABLE` and kills background CPU thieves first, because a benchmark with
any of them live reads several fps low.

### What it looks like — `retro-infer` fleet console

`scripts/retro_infer_console.py` is a live, menu-driven terminal dashboard
(`rich`-based — full color, progress bars, a real-time GPU/throughput gauge),
not a run-once CLI: it keeps repainting while discover/train/dist-infer/
infer/bench/pipeline actions run in the background, fed by a synthesized
status bus (the agent/engine protocol has no native telemetry channel, so
every "live" figure here is timing the orchestration scripts already
capture — see [`retro-infer/docs/OPERATIONS.md`](../retro-infer/docs/OPERATIONS.md)
for exactly what's real vs. honestly-labeled-as-estimated). Actual captured
output from a real `dp-train` run sharded across a Pentium III/Voodoo3 and an
Athlon/Voodoo5:

```
 RETRO-INFER FLEET   12:02:48  db:ok  bus:1 active
╭───────────────── fleet ──────────────────╮╭────────── active runs ───────────╮
│  ▶ 192.168.1.124  ADMIN   cpu-sse   READY ││ dp-train-40aa3d  train  ████░ 90%│
│    192.168.1.143  1GHZ    cpu-3dnow READY ││                                  │
╰──────────────────────────────────────────╯╰──────────────────────────────────╯
 gpu / throughput: 192.168.1.124 — no vendor GPU-utilization tool, showing
 measured CPU ops/sec instead (honest > guessed)
 ops/sec (last 60 samples): ▃▄▅▅▅▅▅▅▅▅▅▅▅▅▅▅
 log: epoch=1 step=18 loss=0.19 allreduce_ms=63 nodes=2 elapsed=3s
 [d]iscover [t]rain [n]dist-infer [i]nfer [b]ench [p]ipeline [l]eaderboard [q]uit
```

On the one real NVIDIA box in the fleet (WHITEBEAST, RTX 4080 SUPER), the
gauge instead polls actual `nvidia-smi` utilization/memory/temperature/power
live — the only box with a reliable always-present vendor tool.

### The plan (phased overview)

**Phase 1 — a dependency-free ML runtime (`retro-infer`, C, i586).** A
single-binary engine cross-compiled with the same MinGW toolchain as the agent
(no CRT beyond system DLLs), supporting both **inference and on-device
training**. Ops: dense/GEMM, conv2d, pooling, activations, softmax, plus the
tree/histogram primitives for gradient boosting; float32 with **int8/int4/binary**
quantized paths (the vintage sweet spot). A compact model format (`.rim` —
quantized weights + manifest) and an offline Python converter (ONNX / a small
trainer → `.rim`). Era-vectorized CPU kernels: **SSE** (P3), **3DNow!**
(K6-2/Athlon), **MMX** integer — reusing the SSE work from the 3dfx ICD.

**Phase 2 — GPU compute backends.**
- **3dfx Voodoo / Glide backend.** No shaders, but the multitexture units and
  color-combine/blend hardware are fixed-function **multiply-accumulate** engines.
  Implement GEMM as render-to-texture accumulation: weights/activations encoded
  as textures, combiners as MACs, framebuffer as the accumulator. 8-bit/channel →
  **binarized/int8 nets** map best. Built on our open `retro3dfx` Glide stack —
  the flagship "impossible" backend.
- **NVIDIA combiner / shader backend.** GeForce 2 `NV_register_combiners`;
  GeForce 3/4 DX8 shaders + `NV_texture_shader`; GeForce FX float textures.
  Multi-pass GEMM/conv via render-to-texture — int8 on GF2–4, float16-ish on GF-FX.
- **Shared GPGPU core.** A common "tensor-over-textures" tiling layer both
  backends specialize, so a kernel is written once against an abstract MAC.

**Phase 3 — the retro agent as ML transport + AI-agent discovery.** The agent's
existing length-prefixed TCP protocol becomes the fleet ML fabric. New frames:
`AI_HELLO` (an agent advertises its inference capability — backend, precision,
GFLOP/s, resident models — extending the UDP discovery beacon), `MODEL_LOAD` /
`MODEL_LIST` (push/enumerate `.rim` models), `TENSOR` (typed tensor in/out for
activations and gradients), and `INFER_RUN`. A brain-side **registry** discovers
which boxes are AI-capable and which models live where, exposed as
`mcp__retro__ai_*` tools so the chat can list, load, train, and infer by asking.
All cross-machine movement — activations between pipeline stages, gradient
allreduce during training — rides the agent, so the whole fleet coordinates over
one transport with no extra daemons.

**Phase 4 — fleet training mode (all GPUs at once).** A "train on the whole
fleet" mode with two strategies coordinated by the brain over the agent:
- **Data-parallel SGD** — each GPU trains on a batch shard; gradients are
  averaged (ring/tree **allreduce** over `TENSOR` frames) each step. Straggler
  handling reuses the brain's failover: a dropped node's shard is reassigned.
- **Distributed gradient boosting** — histogram/split-finding for each tree
  distributed across nodes, aggregated per boosting round.
- **Pipeline parallelism** for models too big for one box — one layer/block per
  machine, activations streamed stage→stage (the Pentium II runs layer 3 while
  the Athlon runs layer 7). Checkpoints (`.rim`) land on the SMB share.

**Phase 5 — tracked metrics + benchmark harness.** Mirror the
[`driver-bench`](../.claude/skills/driver-bench/SKILL.md) pattern: every training
run and inference run keyed by model, machine, GPU/CPU backend, and precision,
landing in the specpicks DB with the **full ML metric set** — training/val
**loss & error rate**, **accuracy / top-5**, **precision / recall / F1**,
**AUC-ROC**, **confusion matrix**, **log-loss**, **RMSE/MAE** (regression),
**perplexity** (LM), **PSNR** (autoencoders), plus systems metrics
**throughput** (img/tok/sec), **latency p50/p99**, and **energy per inference**.
Leaderboards per model × backend × precision.

### Model zoo to build, train, and benchmark

A deliberate spread of model *families* (classical → boosted → neural → their
variations), chosen to fit the envelope (KBs–low MBs, integer-friendly):

| Family | Model | Task | Key metrics |
|---|---|---|---|
| Linear | logistic regression, perceptron | MNIST / tabular | accuracy, log-loss, error rate |
| Instance | k-NN | MNIST | accuracy, inferences/sec (calibration baseline) |
| **Boosting** | **gradient-boosted trees (GBDT)** | tabular classify/regress | log-loss, AUC-ROC, RMSE, trees/sec |
| Bagging | random forest | tabular | accuracy, F1, OOB error |
| Margin | linear SVM | binary classify | accuracy, precision/recall, hinge loss |
| MLP | 2–3 layer dense | MNIST | accuracy, loss curve, err% |
| **CNN** | **LeNet-5** (int8) | MNIST digits | img/sec on Voodoo-GEMM vs GeForce vs SSE |
| CNN variant | **binarized CNN (BNN, XNOR)** | CIFAR-10 (small) | accuracy, top-5, img/sec — best Voodoo showcase |
| Recurrent | char-RNN / **GRU / LSTM** | text gen | perplexity, chars/sec |
| **Transformer** | **nanoGPT-class** (1–6 layers, tiny vocab, int8) | token generation | **tokens/sec**, perplexity, single-box vs fleet pipeline |
| Generative | small VAE / autoencoder | image denoise | reconstruction PSNR, frames/sec |
| Audio | tiny keyword spotting | wake-word off a real SB16 | detection F1, detections/sec |

The GBDT-on-tabular result is the "ML actually works here" proof; the
fleet-pipelined transformer is the "wow" — an end-to-end language model whose
layers each live on a different 25-year-old computer, talking over the agent.

### Good first contributions

- A Glide render-to-texture **GEMM kernel** (Phase 2) against `retro3dfx`.
- An `NV_register_combiners` GEMM pass for GeForce 2 (Phase 2).
- The **int4/int8 weight packer** + ONNX→`.rim` converter (Phase 1).
- A **distributed GBDT** split-finder over `TENSOR` frames (Phases 1, 4).
- The **allreduce** primitive and pipeline scheduler in the brain (Phases 3, 4).
- The **`retro-infer` ASCII console** + live metric stream (Phase 5).

See [`docs/roadmap-fleet-ai.md`](roadmap-fleet-ai.md) for the full milestone
list (M0–M8), each with its deliverables and the acceptance tests to run when
it's implemented. Open an issue with the piece you want to take — custom code,
weird hardware, real numbers.
