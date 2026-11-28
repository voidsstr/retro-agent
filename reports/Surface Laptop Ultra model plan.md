# Addendum: The 128 GB Set and the Latest DeepSeek Models on a Microsoft Surface Laptop Ultra (RTX Spark N1X)

*2026-11-28, final. Supplements "Qwen3.8 Leads a Rebuilt 128 GB Field". Every size is the exact byte count from the Hugging Face API at the pinned commit, re-measured on 2026-11-28, when every pin was still its repo's HEAD (GB = 10^9 bytes). Nothing here has been measured on this unit.*

**The final queue is 14 repos, 83 files and 628.07 GB: three DeepSeek models first, then the report's nine large models in formats that run natively in Windows-on-Arm llama.cpp, with their drafts and projectors.** It leaves 20.52 GB above the NAS's 500 GB floor (1,148.59 GB free on 2026-11-28).
- **DeepSeek.** Nothing newer than DeepSeek-V4.1-Flash-1017 (2026-10-17) had been published as of 2026-11-28 [41]. Every build of it that fits this machine is expert-pruned for coding; the queue takes ISTA's GSQ-RCO Coder, which **only runs with two non-default flags** [42][43]. DeepSeek-OCR-2 (as a ready-made GGUF) and DeepSeek-R1-0528-Qwen3-8B fit easily.
- **One cut.** There is room for one ~80 GB general MoE, not two. The queue keeps Ling-3.2-air and drops DeepSeek-V4-Flash-0731; see Dropped. Swapping them is a one-for-one change.
- **Licences.** Only Qwen3.8-Flash-Next is restrictive. Four repos hold the files NVIDIA's RTX Spark recipes load; Flash-Next's MTP head is unsloth's copy, with weights identical to the recipe's.
- **Before the first run,** work through "Settings and runtime": driver and firmware floors, a memory-split check, a page file and local copies.

## The machine

- **"Surface Ultra" is almost certainly the Surface Laptop Ultra, 1st Edition (15-inch).** Its only 128 GB configuration uses NVIDIA's RTX Spark N1X: a 20-core Arm CPU and a 6,144-core Blackwell GPU (compute capability 12.1, the same silicon as DGX Spark). They share 128 GB of LPDDR5X-9400 at 300 GB/s theoretical, about 260–270 GB/s in practice [1][2][5]. The only other 128 GB Surface is the screenless RTX Spark Dev Box; step 1 tells them apart [3]. The unit has not reported to the fleet inventory.
- **Read the memory split on the machine; do not assume it.** Reviewers and one owner saw 64 GB given to the GPU: 62.5 GB dedicated and 48 GB shared in Task Manager, and about 109.7 GiB in CUDA [4][5]. No Microsoft source states the factory value [37].
- **Spill and commit.** llama.cpp spills whatever does not fit the carveout into Windows-managed shared memory, which reads 13–15% slower; gpt-oss-120b kept 92% of its decode speed with almost all its weights there [6][17]. Windows charges every GPU allocation to commit [7][8], and NVIDIA warns that taking the whole GPU budget can make the system unresponsive [2].
- **Budget resident weights, not download size: about 70 GB is comfortable and 85 GB is the ceiling.** The largest load measured on a Surface is an 86.9 GB file at an ~82 GB carveout [6]. Two queued models keep a large table on disk and read it on demand: Flash-Next (28.8 GB; 98.7 GB download, ~70 GB resident) [9] and the DeepSeek V4.1 Coder (110.6 GB; 183.7 GB download, ~74 GB resident) [42][43].

## Final queue: DeepSeek first, then most valuable for this machine

| # | Repo @ commit | Files | GB | Why |
|---|---|---|---|---|
| 1 | `ISTA-DASLab/DeepSeek-V4.1-Flash-1017-GSQ-RCO-Coder-GGUF` @54229d38 | `IQ2_XXS/*` (5 shards), `DeepSeek-V4.1-Flash-Engram-IQ4_NL.gguf`, `mmproj-DeepSeek-V4.1-Flash-1017-BF16.gguf`, `chat_template.jinja`, `expert-selection/*`, README, `.gitattributes` (11) | 183.691 | The newest DeepSeek, MIT, with vision. Keeps 192 of 384 experts, chosen for code, agentic tool use, long context and vision: 1.05 bits per original parameter. ~74 GB resident; the 110.6 GB Engram table stays on the SSD. **A coding model with a disputed agentic loss** (see below) [42][47]. |
| 2 | `moonbox-dev/DeepSeek-OCR-2-GGUF` @cd260e61 | `deepseek-ocr-2-BF16.gguf`, `mmproj-deepseek-ocr-2-F16.gguf`, README, `LICENSE.txt`, `.gitattributes` (5) | 6.804 | DeepSeek-OCR-2 (2026-01-27), Apache-2.0: document OCR and document-to-markdown, 8K context. Converted from the official commit aaa02f38 with mainline llama.cpp b12621. The text weights were byte-identical in every tensor sampled, and the projector matches within F16 rounding. ~11 GB peak [49]. |
| 3 | `unsloth/DeepSeek-R1-0528-Qwen3-8B-GGUF` @eb48357c | `DeepSeek-R1-0528-Qwen3-8B-Q8_0.gguf`, README, `.gitattributes` (3) | 8.710 | The newest small DeepSeek model, MIT: a dense 8B reasoner (AIME24 86.0, GPQA-Diamond 61.1 on DeepSeek's card) at near-lossless Q8_0. ~13 GB at 32K, ~28 GB at 128K [53]. |
| 4 | `unsloth/Qwen3.8-Flash-Next-GGUF` @f5d175de | `UD-IQ4_XS/*`, `mmproj-BF16.gguf`, `mtp-Qwen3.8-Flash-Next-Q8_0.gguf`, 3 READMEs, `.gitattributes` (10) | 98.717 | The strongest model that fits (AA 28). NVIDIA's recommended 128 GB RTX Spark recipe: ~70 GB resident, 36.6 tok/s with MTP [9][25]. **Restrictive licence: under Qwen Community 1.0, model-as-a-service, AI-assistant and AI-coding businesses need a separate commercial licence; internal use is exempt** [22]. |
| 5 | `unsloth/Qwen3.8-27B-GGUF` @4af51b35 | `Qwen3.8-27B-UD-Q4_K_XL.gguf`, `mmproj-F16.gguf`, README, `.gitattributes` (4) | 18.587 | The Apache-2.0 anchor (AA 20), with vision and computer use. Unsloth Dynamic 3.1 [11]. ~38–40 GB at 262K, inside a 64 GB carveout. |
| 6 | `incoai/Qwen3.8-27B-DFlash2-GGUF` @144eb065 | `Qwen3.8-27B-DFlash2-Q4_K_M.gguf`, README, `.gitattributes` (3) | 1.143 | The draft NVIDIA's optimized RTX Spark recipes use for #5: 37–40 tok/s on N1X, against 16.5 tok/s plain on a Surface [10][6]. |
| 7 | `lmstudio-community/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF` @71639801 | `…-Q4_K_M-*` (2 shards), README, `.gitattributes` (4) | 70.103 | The target of NVIDIA's validated Windows-on-Arm recipe: 45.7 tok/s with the LiLiCorr draft at 262K, 79 GB minimum [12]. OpenMDW-1.1, vision, 1M context. |
| 8 | `unsloth/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF` @75a58290 | `mmproj-BF16.gguf`, `LiLiCorr/*`, README, `.gitattributes` (4) | 3.025 | The recipe's projector and LiLiCorr draft. Fetch with #7 or not at all. |
| 9 | `unsloth/Qwen3-Coder-Next-GGUF` @ce09c67b | `UD-Q6_K/*`, README, `.gitattributes` (5) | 65.789 | Apache-2.0 coder, 3B active, no thinking phase; ~35–45 tok/s projected. Replaces the FP8: as a GGUF it sits at the 85 GB ceiling, and llama.cpp has no FP8 MoE prefill kernel yet [24]. |
| 10 | `bartowski/Ling-3.2-air-GGUF` @2073edb5 | `Ling-3.2-air-Q4_K_M/*`, `mmproj-Ling-3.2-air-f16.gguf`, README, `.gitattributes` (6) | 81.269 | MIT, AA 23, 5.5B active, vision and MTP [56]. A ceiling-band load: 78.7–81.3 GB resident. **The open llama.cpp bug #33079 (still open on 2026-11-28, no fix PR) makes it loop after ~5–15K tokens until patched** [14]. |
| 11 | `thinkingmachines/Inkling-2-Mini` @c9d02830 | whole repo (15) | 20.192 | AA 20.1 with 3.4B active; leads on documents and screen grounding; 1M context; Apache-2.0. Runs as published in vLLM or SGLang under WSL2 (46 tok/s on a 128 GB MSI N1X), or natively after a lossless host conversion [13]. |
| 12 | `bartowski/Nanbeige_Nanbeige4.3-33B-GGUF` @9beb6842 | `Nanbeige_Nanbeige4.3-33B-Q4_K_M.gguf`, README, `.gitattributes` (3) | 20.789 | AA 20, which AA calls Pareto-optimal for its size; Apache-2.0. Dense: ~11–13 tok/s. |
| 13 | `unsloth/gemma-4-31B-it-qat-GGUF` @43cc1aeb | `gemma-4-31B-it-qat-UD-Q4_K_XL.gguf`, `mmproj-F16.gguf`, `mtp-gemma-4-31B-it.gguf`, README, `.gitattributes` (5) | 18.767 | Multilingual and vision, Apache-2.0. Google's QAT weights on their own Q4_0 grid (KLD 0.014, against 0.093 for a naive Q4_0), with the matching QAT drafter [15]. |
| 14 | `bartowski/K2-Horizon-32B-GGUF` @664ac535 | `K2-Horizon-32B-Q6_K.gguf`, `layouts/K2-Horizon-32B-Q6_K.*`, README, `.gitattributes` (5) | 30.481 | The fully open pick (data, code and checkpoints), Apache-2.0; ~9 tok/s. Built from the final weights. |
| | **Total** | **83 files** | **628.067** | |

Each category has at least one permissively licensed model:
- **Reasoning and agentic:** Ling, Qwen3.8-27B, Nemotron and Nanbeige behind Flash-Next; R1-0528-Qwen3-8B when a small model is enough.
- **Coding:** Qwen3-Coder-Next, the DeepSeek V4.1 Coder and Qwen3.8-27B.
- **Vision and documents:** Qwen3.8-27B, Inkling, Gemma, Nemotron and DeepSeek-OCR-2. PaddleOCR-VL-1.6 is already archived.
- **Small, fast and fully open:** Inkling, R1-0528-Qwen3-8B and K2-Horizon. MiniCPM5-2B is already archived.

## The DeepSeek models on this machine

### 1. DeepSeek-V4.1-Flash-1017, GSQ-RCO Coder IQ2_XXS

**Two flags are mandatory.** With either one missing it will not start, or not fit.
- **`-lzm on`.** The N1X GPU reports itself as integrated, so b12835 types it as an iGPU, turns mmap off, and resolves the default `-lzm auto` to off [2][43][44]. llama.cpp would then try to hold the 110.6 GB Engram table in RAM beside the 72 GB backbone, which cannot fit. With `-lzm on`, the table is mapped from the file and read row by row.
- **`--ple <path to DeepSeek-V4.1-Flash-Engram-IQ4_NL.gguf>`.** The five shards in `IQ2_XXS\` declare six, and the sixth, the Engram, sits at the repo root.
  - Without `--ple`, b12835 stops with "failed to load GGUF split …-00006-of-00006.gguf". With it, all 1,043 tensors load (tested on header-only copies with the b12835 loader) [45].
  - The alternative is ISTA's hard link, on the same NTFS volume only: `mklink /H IQ2_XXS\DeepSeek-V4.1-Flash-1017-GSQ-RCO-Coder-IQ2_XXS-00006-of-00006.gguf DeepSeek-V4.1-Flash-Engram-IQ4_NL.gguf` [42].
- **Also:** `-np 1`, because the server's default runs 4 slots, each holding a full-length DSV4 cache stream; and an explicit `-c` [43].

```
llama-server -m IQ2_XXS\DeepSeek-V4.1-Flash-1017-GSQ-RCO-Coder-IQ2_XXS-00001-of-00006.gguf --ple DeepSeek-V4.1-Flash-Engram-IQ4_NL.gguf -lzm on -ngl 999 -fa on -c 131072 -np 1 --mmproj mmproj-DeepSeek-V4.1-Flash-1017-BF16.gguf --reasoning on --reasoning-effort 50
```

- **Reasoning effort 50** is ISTA's evaluation setting; the template's default, `high`, is 75. The template accepts `50` or `low` [42]. A DGX Spark user found it over-thinks at the default [46].
- **Memory.** 71.66 GB of weights go on the GPU, plus 0.97 GB of projector; the 0.46 GB token embedding stays in host RAM. The KV cache is tiny (430 MiB at 128K).
  - Totals with `-np 1 -ub 512`: 72.4 GB at 32K, 73.8 GB at 128K, and 74.7 GB at 128K with the projector. With `-ub 2048`: 77.7 GB.
  - At the 64 GB default carveout, 4.9–7.1 GiB spills into shared memory, so the page file is mandatory.
  - About **80 GB dedicated** keeps everything in the carveout and leaves Windows ~48 GB, which also caches Engram rows. 96 GB is not needed.
- **Disk.** Keep the whole folder on the NVMe. A cold 512-token prompt batch reads about 24,600 scattered 4 KB pages (~100 MB) from the Engram. b12835's Windows path maps the whole file read-only and prefetches per batch. It is proven on an N1X only for Flash-Next's 28.8 GB table, never for this 110.6 GB one.
- **Speed.** About 27–31 tok/s decode on a DGX Spark (GB10, the same silicon; runtime not stated) [46]. Expect slow prefill: the IQ1_M experts, 29.7 GB across 30 of 40 layers, have no CUDA MMQ kernel, so prompt batches fall back to per-expert dequantize plus cuBLAS. That is read from source, not measured on N1X.
- **Quality is disputed.**
  - ISTA reports SWE-bench Verified 77.00 against 81.20 for the base model, and LiveCodeBench v6 88.57 against 89.71, at effort 50. ISTA states that degradation outside code, agentic tool use, long context and vision is an accepted cost, and points general use to its unpruned builds, whose 138 GB backbone does not fit here [42].
  - Unsloth, a competing quantiser, found the Coder "does much worse on Agentic tasks": 47.6% on Aider Polyglot against 78.2%, for a build it is "only 20% smaller" than. On its chart, DeepSWE, Terminal Bench 2.1 and Automation Bench score 38.1, 56.9 and 26.0, against 71.4, 72.6 and 52.7 for an 8-bit reference [47].
  - No neutral evaluation exists, and DeepSeek's own DeepSWE 77.0 belongs to the full model [41]. **Use it as a coding model, not for general chat.**
- **Known issues.**
  - If experts are ever moved to the CPU (`--n-cpu-moe`, `-ot`), add `--no-op-offload` (#32367).
  - If `common_fit_params` asserts at load, use `--fit off` (#31385).
  - The prompt-cache bug #30944 is fixed in b12375 and later [48].

### 2. DeepSeek-OCR-2

```
llama-mtmd-cli -m deepseek-ocr-2-BF16.gguf --mmproj mmproj-deepseek-ocr-2-F16.gguf -ngl 999 -fa off -c 8192 --image page.png -p "<|grounding|>Convert the document to markdown." --chat-template deepseek-ocr --temp 0 -n 2048 --dry-multiplier 0.8 --dry-base 1.75 --dry-allowed-length 2 --dry-penalty-last-n 64 --dry-sequence-breaker none
```
- **Prompts.** Use `Free OCR.` for plain text. The trained context is 8,192 tokens, and one page costs at most ~1,121 image tokens.
- **`-fa off`** is the tested recipe (PR #20975 and the moonbox card), and it sidesteps #28112; output matched with `-fa on` [49][51].
- **DRY settings** stand in for the original's `no_repeat_ngram_size`. The paper still reports repetition on 4.17% of images [50][51].
- **For `llama-server`,** add `--chat-template deepseek-ocr --no-jinja`. With jinja on, that template fails with "number of bitmaps (1) does not match number of markers (0)" (#21022) [51].
- **Use the CUDA build, not Vulkan.** On Vulkan the SAM rel-pos F32 matmuls fall back to the CPU (#30771) [51].
- **Footprint.** About 11.4 GB with flash attention off (the tested recipe) and 10.5 GB with it on, at 8K on a 6-tile page. That is inside the default carveout.
- **Quality.** OmniDocBench v1.5 overall is 91.09, against 87.36 for DeepSeek-OCR v1 and 92.86 for PaddleOCR-VL, which is already archived as 1.6 [50]. Keep the text model at BF16 or Q8_0. On the same decoder family, Q4_K_M rose to 15.64% CER from 0.78% [52].

### 3. DeepSeek-R1-0528-Qwen3-8B

```
llama-server -m DeepSeek-R1-0528-Qwen3-8B-Q8_0.gguf -ngl 999 -fa on -c 65536 --temp 0.6 --top-p 0.95 --top-k 20 --min-p 0
```
- **Pass the sampling flags.** The GGUF carries no sampling keys, so llama-server would otherwise use temp 0.8 and top_k 40.
- **Context.** Use 64K–128K for hard maths; DeepSeek's scores used up to 64K tokens of generation. At 128K the f16 KV makes the total ~28 GB, still inside the default carveout [53].
- **Optional attention-scale fix.** `--override-kv qwen3.rope.scaling.attn_factor=float:0.8782489` restores the scale DeepSeek added in its "Small fix" commit 6e8885a6. The GGUF lacks the key, so llama.cpp scales attention logits ×1.30. The effect is unmeasured; A/B it with `llama-perplexity` [53].
- **Chat and reasoning only.** R1's tool-call markers are not tokens in this vocabulary. Raw `/completion` prompts must start with `<｜begin▁of▁sentence｜>`, because add_bos is false.
- **Speed.** ~25–28 tok/s estimated, from a 7B Q8_0 at 29.4 tok/s on a DGX Spark [54]. Long or looping reasoning is reported at every precision, BF16 included.

## Settings and runtime

**Step 0: before you start (once).**
- **Driver.** Read the version in `nvidia-smi`, or in Device Manager > Display adapters > NVIDIA RTX Spark N1X > Driver; the last five digits give it (32.0.16.2114 = 621.14).
  - The minimum is **616.41**, CUDA 13.5's RTX Spark floor [33]. Use **620.91 or later**: NVIDIA's RTX Spark Qwen3.8 recipes were measured on it [9][10], and no public test has run a CUDA 13.5 build on an older driver.
  - Surface update 200.0.9.0 installs 621.14 [34].
- **Firmware.** Install "Microsoft Corporation System Hardware Update (200.0.7.0)" or later from Windows Update, then restart. It fixes extended reboot times, flicker and unexpected restarts; the newest, 200.0.9.0, includes it [34]. A Dev Box numbers its updates differently [35].
- **NVIDIA app 11.0.9.565 or later.** It is the first release with RTX Spark support and the slider at System > Advanced (GPU Settings) > "Dedicated GPU memory (GB)", 4–96 GB. Each change needs a restart [18][6].
- **Known issue #28112.** About 3 in 10 starts on an N1X aborted with CUDA "shared object initialization failed" in fattn-mma-f16. The issue was closed as stale, and b12835 has the same code [36]. Retry. If it keeps failing, run once with `-fa off` and a short `--ctx-size`; `-fa auto` fails the same way.

**Step 1: read the machine before trusting any memory figure.**
- Settings > System > About should say **Surface Laptop Ultra** and **128 GB (64 GB usable)**.
- Device Manager > Display adapters > NVIDIA > Properties > Details > Hardware Ids should show `PCI\VEN_10DE&DEV_2E03` [3].
- Task Manager > Performance > GPU should show about **62.5 GB dedicated and 48 GB shared** [4].
- If a memory figure differs, set Dedicated GPU memory to **64**, restart and read again; at 96/32 Windows keeps only about 30.5 GB [6].
- If About says **Surface RTX Spark Dev Box**, or the ID is `DEV_2E13`, its carveout default and range are unpublished. Record both before using any memory figure here, all of which assume 62.5 GiB dedicated.

**Step 2: disk, page file and local copies.**
- **Free space.** The set is 628.1 GB (584.9 GiB), and the page file can grow to 128 GiB. Explorer counts in GiB, so together they need about 713 "GB", out of the ~931 a 1 TB SSD shows before Windows and apps. **Copy only the models you will run;** the DeepSeek V4.1 Coder alone is 183.7 GB.
- **Page file.** In SystemPropertiesPerformance.exe > Advanced > Virtual memory > Change, untick automatic management. Choose Custom size, 98,304 MB initial and 131,072 MB maximum, click Set, and restart [7].
- **Copy, verify, then run.** Copy each model folder from the NAS to the NVMe, signed in with your NAS account; a robocopy exit code of 8 or above is a failure. Then run the check below in the copied folder; it must print `bad=0`.
  - It reads the `SHA256SUMS` file that `scripts/models/hfmirror.py` writes in every folder.
  - Verify before patching anything, because the Ling workaround changes shard 1's hash.
  - The dev host reads this NAS at ~59 MB/s, so the whole set takes about 3 hours. Windows is unmeasured.

```
robocopy "\\192.168.1.122\files\Files\AI-Models\<org>\<repo>" "C:\models\<org>\<repo>" /E /J /R:2 /W:5
$b=0; gc SHA256SUMS | % { $h,$f = $_ -split '  ',2; if ((Get-FileHash -A SHA256 -LiteralPath $f).Hash -ne $h) { "BAD $f"; $b++ } }; "bad=$b"
```

- **Run from the local copy.** Point `-m`, `--mmproj`, `--ple` and `-md` at local files, never at a UNC path or a mapped drive. NVIDIA's recipes use `-hf`, `-hff`, `--mmproj-url` and `-hfrd`, which download from Hugging Face; replace them with local paths.
- **Keep the two on-disk tables on the NVMe:** Flash-Next's shard 4 (28.8 GB) and the V4.1 Engram (110.6 GB).
  - Over SMB every row read is a network round trip.
  - If the share drops, a fault on the mapped file (EXCEPTION_IN_PAGE_ERROR) crashes llama-server [38].
  - Copy every shard. Flash-Next without `--ple` stops if shard 4 is missing [39].

**Step 3: before any load of 75 GB or more.**
- **Which loads.** Flash-Next (~80 GB at 262K), Nemotron (~79 GB), Ling (~82.5 GB text-only, 85–88 GB with MTP and images at 262K) and the V4.1 Coder (~74–78 GB). Coder-Next at 262K (~74 GB) is close enough to treat the same way.
- **What to do.** Close browsers, IDEs, Docker/WSL and other model servers. After the load, and again after the first long prompt, check Task Manager > Memory: it should show at least 16 GB Available, with Committed below its limit. If either gets close, stop and lower `--ctx-size`.
- **Why.** Windows sizes the GPU budget from available memory, llama.cpp ignores NVIDIA's over-budget notifications, and a full budget can make the system unresponsive [2].
- **Measured on a Surface** running a model, 10 browser tabs and a 16 GB script, commit peaked at [6]:
  - 103.1 of 134.2 GB at 64 GB dedicated;
  - 108.0 of 108.8 GB at 82 GB;
  - 101.8 of 102.9 GB at 96 GB.

**Step 4: after a session at a raised carveout** (Ling at 82–88 GB, the V4.1 Coder at ~80 GB): set Dedicated GPU memory back to 64, restart, and repeat step 1. At 82 GB Windows keeps only 44.5 GB, and the same test left 0.8 GB of commit headroom, against 31 GB at 64 [6].

**Step 5: runtime.** Use llama.cpp b12835 or newer [16].
- Unzip `llama-bNNNNN-bin-win-cuda-13.5-arm64.zip` and `cudart-llama-bin-win-cuda-13.5-arm64.zip` into one folder.
- Builds are GitHub pre-releases; the "Latest" badge points at a release with no binaries.
- Run natively, not in WSL2, where llama.cpp and Ollama size the GPU from the VM's RAM [17].

**Step 6: every run.**
- Pass `-ngl 999 -fa on` and an explicit `--ctx-size`. Left to `--fit`, llama.cpp chose a 1M context on an N1X and left 8.5 GiB of commit [8].
- Add `--parallel 1` (`-np 1`) whenever a draft model is loaded, and always for the V4.1 Coder.
- Run plugged in, on Best performance; battery mode costs 14–25% [19][20].

All paths in the flags below point to local copies. The DFlash2 draft, and Nemotron's projector and draft, sit in their own repos' folders.

| Model | Extra flags | Decode, tok/s |
|---|---|---|
| DeepSeek V4.1 Coder | `--ple DeepSeek-V4.1-Flash-Engram-IQ4_NL.gguf -lzm on -np 1 -c 131072 --mmproj mmproj-DeepSeek-V4.1-Flash-1017-BF16.gguf --reasoning on --reasoning-effort 50`; ~80 GB carveout, or 64 with spill (full command above) | 27–31 measured (DGX Spark) |
| DeepSeek-OCR-2 | `llama-mtmd-cli`, `--mmproj mmproj-deepseek-ocr-2-F16.gguf -c 8192 --chat-template deepseek-ocr --temp 0` plus the DRY flags (above) | not measured |
| R1-0528-Qwen3-8B | `-c 65536 --temp 0.6 --top-p 0.95 --top-k 20 --min-p 0` | ~25–28 (estimate) |
| Flash-Next | `--mmproj mmproj-BF16.gguf -md mtp-Qwen3.8-Flash-Next-Q8_0.gguf --spec-type draft-mtp --spec-draft-n-max 3 -lzm on --ctx-size 262144`. `-lzm on` is mandatory: on this iGPU `auto` resolves to off and loads the 28.8 GB table into RAM [32] | 36.6 measured (NVIDIA, N1X, earlier upload) |
| Qwen3.8-27B | `--mmproj mmproj-F16.gguf -md <incoai folder>\Qwen3.8-27B-DFlash2-Q4_K_M.gguf --spec-type draft-dflash --spec-draft-n-max 7 --ctx-size 262144`. For image prompts use `--spec-type draft-mtp`, the built-in head | ~35 with the draft, ~15 plain (estimates; 37.1 and 16.5 measured on the earlier Q4_K_M) |
| Nemotron 3.5 Super VL | `--mmproj <unsloth folder>\mmproj-BF16.gguf -md <unsloth folder>\LiLiCorr\lilicorr-…-NVFP4.gguf --spec-type draft-lilicorr --spec-draft-n-max 5 --spec-draft-ngl 999 --fit off --ctx-size 262144 -b 4096 -ub 4096` | 45.7 measured (NVIDIA, N1X) |
| Qwen3-Coder-Next | `--jinja --ctx-size 262144 --temp 1.0 --top-p 0.95 --top-k 40 --min-p 0.01` | ~35–45 (DGX Spark proxy) |
| Ling-3.2-air | Carveout ~82–88 GB, then back to 64; `--spec-type draft-mtp`. Until #33079 is fixed, for text work zero bytes 2507–2522 of shard 1 in the laptop's copy, after its SHA-256 check; images then lose their 2D positions. Never patch the NAS copy [14] | ~30–38 (estimate; Ling 3.0 Flash Q4_K_M: 44.2 on DGX Spark [57]) |
| Inkling 2 Mini | Either `vllm/vllm-openai:inkling-2-mini` in WSL2 with a capped KV pool, or convert with b12835 (`convert_hf_to_gguf.py --outtype auto --fp8-as-q8`, NVFP4 overrides on the layer 0–19 experts, `--mmproj`, `--dspark`) and run with `-ngl 999` and no CPU expert offload | 46 (vLLM) or 36–38 (llama.cpp b12608), measured on an MSI N1X |
| Nanbeige4.3-33B | `--jinja --ctx-size 131072`; 512K needs `-ctk q8_0 -ctv q8_0` | ~11–13 (estimate) |
| Gemma 4 31B QAT | `--mmproj mmproj-F16.gguf -md mtp-gemma-4-31B-it.gguf --spec-type draft-mtp --spec-draft-n-max 3 -np 1 --ctx-size 131072`. `-np 1` avoids an open startup abort [23]; add `-b 2048 -ub 2048` for 1120-token images | ~11–16 plain, about 2x with MTP (projected) |
| K2-Horizon-32B | b12830 or newer; `--jinja --temp 1.0 --top-p 0.95 --ctx-size 65536` (131072 with `-ctk q8_0 -ctv q8_0`) | ~9 (estimate) |

### If Smart App Control blocks llama.cpp

**Why it blocks.** The official llama.cpp zip is unsigned: `llama-server.exe` and `ggml.dll` in b12835 carry no Authenticode certificate. Smart App Control (SAC) runs only apps that Microsoft's cloud service vouches for or that carry a valid signature, and it has no per-app exception [26].
- A 128 GB Surface showed "Bad Image" [4].
- On RTX Spark laptops, XDA saw llama.cpp blocked while Ollama ran [29].
- **The DeepSeek V4.1 Coder and Flash-Next have no proven signed route** (table below).

**Assume turning SAC off is permanent.**
- Microsoft says recent updates let SAC be turned back on without a clean install [26]. For 26H1, KB5083806 (build 28000.1896) says so too, but it is "now beginning to roll out" [27].
- No N1X or Surface owner has reported turning it back on, and Microsoft Q&A answers still point to Reset this PC [28].
- Check that `winver` shows 28000.1896 or later before deciding.
- Developer Mode also switches SAC off. With optional diagnostic data off, SAC can only return through a reset [26].

**Signed routes that keep SAC on.** Signatures were checked on 2026-11-28; neither app has been tested on a Surface.
- **Ollama v0.40.19**, signed by Ollama Inc., runs llama.cpp b12734 as its own `llama-server` [30].
- **LM Studio 0.4.29 build 2**, signed by Element Labs, runs "CUDA 13 llama.cpp (Windows ARM)" engine 2.83.0, which is b12720 [31].
- **Foundry Local** runs with SAC on, but only its own ONNX catalog [4].

What each front end can set at its bundled build [30][31][32]:
- **Lazy mode (`-lzm on`).** LM Studio: set "On-Demand Tensor Loading" to On. Ollama has no setting; the only route is the user environment variable `LLAMA_ARG_LAZY_MODE=on`, which is untested.
- **The V4.1 Engram.** Both engines include external PLE loading (PR #31185, b12233) [45]. LM Studio can pass `--ple` through its llama.cpp argument override (0.4.24+), or load the `mklink` layout as a normal six-shard model.
- **Separate draft GGUF.** Ollama: add a `DRAFT ./draft.gguf` line and `PARAMETER draft_num_predict N`; the draft type is read from the file. LM Studio: Draft MTP, MTP Sidecar or DFlash Sidecar; the latter also runs DFlash2 and LiLiCorr heads.
- **Local projector.** Ollama: add a second `FROM ./mmproj….gguf` line. LM Studio: keep the mmproj in the model's folder.
- **One slot.** Ollama defaults to 1. LM Studio's Max Concurrent Predictions defaults to 4 with a unified KV cache; set it to 1.
- **Fixes.** Both builds have qwen4exp MTP, inkling2_loop, gemma4-assistant MTP, the pixtral tokenizer fix (#30960) and K2 #30335. Both lack K2's tool-call fix #32993 (b12830) and Inkling's GB10 decode speed-up #33186 (b12828).

| # | Queued item | Ollama v0.40.19 | LM Studio 0.4.29 |
|---|---|---|---|
| 1 | DeepSeek V4.1 Coder | **No**: needs `-lzm on` | Untested: On-Demand Tensor Loading = On, `--ple` override or the `mklink` layout, Max Concurrent Predictions = 1 |
| 2 | DeepSeek-OCR-2 | Untested; use `llama-mtmd-cli` | Untested; use `llama-mtmd-cli` |
| 3 | R1-0528-Qwen3-8B | Yes; set `num_ctx` and temperature 0.6 | Yes |
| 4 | Qwen3.8-Flash-Next | **No**: needs `-lzm on` | Yes: On-Demand Tensor Loading = On; MTP head as MTP Sidecar |
| 5 | Qwen3.8-27B | Yes; set `draft_num_predict` for the built-in MTP head | Yes (Draft MTP) |
| 6 | DFlash2 draft for #5 | Yes, auto-detected (`DRAFT`, `draft_num_predict 7`) | Yes: DFlash Sidecar, Max Concurrent Predictions = 1 (#31656 [40]) |
| 7 | Nemotron Q4_K_M | Yes | Yes |
| 8 | Nemotron projector + LiLiCorr | Yes, auto-detected; `--spec-draft-ngl 999` and `--fit off` only through global llama-server environment variables (untested) | Yes: DFlash Sidecar, or the override `--spec-type draft-lilicorr --spec-draft-ngl 999` |
| 9 | Qwen3-Coder-Next | Yes | Yes, with Max Concurrent Predictions = 1 |
| 10 | Ling-3.2-air | Yes, with the #33079 loop bug | Yes, with the #33079 loop bug |
| 11 | Inkling 2 Mini | No as queued: safetensors need Ollama's MLX runner, which the Windows ARM64 build lacks; yes after GGUF conversion, without #33186 | No as queued (GGUF only); yes after conversion, without #33186 |
| 12 | Nanbeige4.3-33B | Yes; set `num_ctx` | Yes |
| 13 | Gemma 4 31B QAT | Yes: `DRAFT` gives draft-mtp, and the default single slot avoids #31482 | Only with Max Concurrent Predictions = 1 (#31482) |
| 14 | K2-Horizon-32B | Text only: tool calls need b12830 | Text only: needs an engine at b12830 or later |

**Never load Flash-Next or the DeepSeek V4.1 Coder where lazy mode cannot be set to on, and that includes Ollama.** With `auto` on this iGPU, their tables (28.8 GB and 110.6 GB) would go into RAM on top of ~70–74 GB of GPU weights. That is past the commit headroom measured on N1X machines; for the V4.1 table it is past physical memory.

## Dropped

- **DeepSeek-V4-Flash-0731** (`AtomicChat/DeepSeek-V4-Flash-0731-GGUF` AD-IQ2_XXS @17eb08de, 7 files, 78.532 GB, MIT). There is room for one ~80 GB general MoE, and Ling-3.2-air is the better one for this machine.
  - **Fit does not decide it.** Both are ceiling-band loads. 0731 puts 78.1 GB on the GPU and wants an ~84 GB carveout; Ling is 78.7–81.3 GB resident and wants 82–88 GB.
  - **Quality at the quant that fits.** 0731's 2.06-bpw rung measures KLD 0.454 and 77.5% top-1 against AtomicChat's lossless build, and AtomicChat's own sizing table recommends it for no memory size [55]. Ling's Q4_K_M is a 4-bit build of a model scoring 23 on AA's Intelligence Index v5 [56].
  - **Speed, modality and platform evidence.** On a DGX Spark, 2-bit V4-Flash-0731 decodes at ~17–20 tok/s [59] and Ling 3.0 Flash Q4_K_M at 44.2 [57]. Ling has vision and MTP; 0731 is text-only. Ling 3.0 Flash (same architecture) completed AgentPerf-local on a 128 GB Surface prototype [21]; no DeepSeek V4 run on an N1X has been published.
  - **DeepSeek is still covered.** The full V4.1-Flash-1017 scores 42.3 on Terminal-Bench 4.0 and 77.0 on DeepSWE, against 7.0 and 54.4 for 0731 [41].
  - **What 0731 alone offers:** the only unpruned, general-purpose DeepSeek chat model, with no patch needed. Ling needs the #33079 workaround.
  - **To prefer 0731, swap it for Ling.** It takes the same slot, for a 625.33 GB total. Run it with `-ngl 999 -fa on -np 1 -c 131072`, the default f16 KV cache and an ~84 GB carveout.
    - Ignore the card's `-fa off`, which is stale (#26509).
    - `-np 1` also avoids #25259.
    - Before trusting tool calls, run an exact-echo canary at temp 0 (#28132) [58].
- **`deepseek-ai/DeepSeek-OCR-2` @aaa02f38** (16 files, 6.789 GB). llama.cpp cannot load these safetensors; #2 is a conversion of this same commit. They stay on Hugging Face as the master.
- **DeepSeek builds not taken.**
  - `nace-ai/DeepSeek-V4.1-Flash-Coding-GGUF` (71.8 GB resident) has thinner evidence than ISTA's build, and one malformed-output report.
  - The V4.1 DSpark drafters (~7.9 GB) have no measured llama.cpp speed-up with the pruned Coder.
  - Builds of 84.65–85.6 GB sit at the ceiling: prometheusAIR's 0731 and Vision-Exp IQ2_XXS, and AtomicChat's AD-IQ2_XS. Every unpruned V4.1 build is 120.7 GB or more.
- **Swapped out in the first Surface pass,** all still on Hugging Face. The BF16 masters of Qwen3.8-27B, Nanbeige4.3-33B, K2-Horizon-32B and Gemma 4 31B would decode at ~4–5 tok/s here. Nemotron's NVFP4 checkpoint runs only in vLLM, SGLang or TRT-LLM; for Qwen3-Coder-Next-FP8, see #9; and the non-QAT Gemma drafter cannot drive a QAT target.
- **Alternatives not taken.**
  - unsloth's earlier Qwen3.8-27B UD-Q4_K_M at `4ca72078`, the file NVIDIA validated [10][21]: hfmirror pins one commit per repo.
  - Qwen's static Coder-Next Q6_K, which uses a legacy layout.
  - ggml-org's plain Gemma Q4_0, which has the non-QAT projector.

## Already on the NAS, and the spare room

- **Already archived.**
  - `openai/gpt-oss-120b` converts losslessly on the Linux host into the 63.4 GB MXFP4 GGUF that ran at 63.9–64.2 tok/s on 128 GB Surfaces [6].
  - PaddleOCR-VL-1.6 and MiniCPM5-2B have official GGUFs; Apriel-1.5-15B-Thinker converts on the host.
  - Llama-3.3-Nemotron-Super-49B needs quantizing to ~30–41 GB first.
  - Mistral Small 3.2's vision projector cannot be built from the archived files.
  - Qwen3-235B and GLM-4.6 have no usable build under 85 GB. GLM-5.1, Kimi-K2 and DeepSeek-V4-Pro-0813 (whose smallest GGUF is 464.6 GB) are far over it.
- **Spare room.** 20.5 GB remains above the floor, so nothing else fits with a 10 GB margin. ggml-org's Inkling 2 Mini NVFP4 GGUF (18.3 GB) could replace #11 once verified.
- **Licence texts.** For #4 and #14 they exist only in `Qwen/Qwen3.8-Flash-Next` and `IFM/K2-Horizon-32B` (3 KB and 11 KB).

## Sources

1. Microsoft, Surface Laptop Ultra 1st Edition tech specs: https://learn.microsoft.com/en-us/surface/tech-specs/surface-laptop-ultra-1stedition
2. NVIDIA RTX Spark porting guide, overview and unified memory (CU_DEVICE_ATTRIBUTE_INTEGRATED): https://docs.nvidia.com/rtx-spark/rtx-spark-porting-guide/latest/overview.html ; https://docs.nvidia.com/rtx-spark/rtx-spark-porting-guide/latest/uma/index.html ; https://docs.nvidia.com/rtx-spark/rtx-spark-porting-guide/latest/uma/umacuda.html
3. NVIDIA, RTX Spark GPU identification: https://docs.nvidia.com/rtx-spark/rtx-spark-porting-guide/latest/gpu-identification.html
4. Owner of a 128 GB Surface (64 GB usable, 112,350 MiB in CUDA, Smart App Control): https://dev.to/holgerimbery/windows-ml-and-foundry-local-on-nvidia-rtx-spark-laptops-48m7
5. Windows Central, RTX Spark review: https://www.windowscentral.com/hardware/nvidia/rtx-spark-review-benchmarks-2026
6. Surface Laptop Ultra 128 GB benchmarks and dedicated-memory sweep: https://dev.to/maruhana/a-120b-model-ran-about-4x-faster-than-a-27b-one-8-local-llms-on-a-surface-laptop-ultra-5cpg ; https://dev.to/maruhana/i-cut-dedicated-gpu-memory-to-4gb-and-a-local-llm-still-ran-at-90-speed-4h64
7. NVIDIA developer forum, commit and page file: https://forums.developer.nvidia.com/t/rtx-spark-on-windows-cuda-allocations-consume-system-commit-even-with-96-gib-dedicated-gpu-memory/386453 ; https://forums.developer.nvidia.com/t/native-vllm-for-rtx-spark-on-windows-arm64-w-qwen3-8-flash-next-fp4-local/387069
8. Unsloth PR #20086 (commit at idle; --fit chose a 1M context): https://github.com/unslothai/unsloth/pull/20086
9. NVIDIA recipe and performance record, Qwen3.8-Flash-Next for 128 GB RTX Spark: https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/models/qwen/qwen3.8-flash-next/rtx-spark/windows/llama-cpp/78gb/iq4-xs/vision-mtp/recipe.yaml ; https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/models/qwen/qwen3.8-flash-next/rtx-spark/windows/llama-cpp/78gb/iq4-xs/vision-mtp/performance.yaml
10. NVIDIA recipes, Qwen3.8-27B on RTX Spark: https://github.com/NVIDIA/local-ai-inference-recipes/tree/main/models/qwen/qwen3.8-27b/rtx-spark/windows/llama-cpp
11. Unsloth, Qwen3.8 guide (Dynamic V3.1): https://unsloth.ai/docs/models/qwen3.8
12. NVIDIA recipe, Nemotron 3.5 Super VL Q4_K_M on RTX Spark: https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/models/nvidia/nemotron-3.5-super-vl-120b-a12b/rtx-spark/windows/llama-cpp/q4-k-m/recipe.yaml
13. Inkling 2 Mini on a 128 GB MSI N1X: https://github.com/GumbiiDigital/inkling-2-fleet-bench/blob/HEAD/reports/rtx-spark-vllm-sglang-h2h.md
14. llama.cpp issue #33079 (Ling 3.x RoPE; open, 2026-11-28): https://github.com/ggml-org/llama.cpp/issues/33079
15. Unsloth, Gemma 4 QAT analysis: https://unsloth.ai/docs/models/gemma-4/qat
16. llama.cpp release b12835: https://github.com/ggml-org/llama.cpp/releases/tag/b12835
17. llama.cpp issue #31670 (WSL2 sizing; shared-memory penalty): https://github.com/ggml-org/llama.cpp/issues/31670
18. NVIDIA app release highlights (11.0.9.565): https://www.nvidia.com/en-us/software/nvidia-app/release-highlights/
19. NVIDIA, RTX Spark power guidance: https://docs.nvidia.com/rtx-spark/rtx-spark-porting-guide/latest/power/index.html
20. Battery penalty: https://www.theneuron.ai/guides/microsoft-surface-laptop-ultra-review-the-local-ai-performance-is-remarkable/ ; https://thenewstack.io/surface-ultra-local-ai/
21. Artificial Analysis, AgentPerf-local on RTX Spark: https://artificialanalysis.ai/articles/nvidia-rtx-spark-agentperf-local
22. Qwen3.8-Flash-Next LICENSE: https://huggingface.co/Qwen/Qwen3.8-Flash-Next/blob/main/LICENSE
23. llama.cpp issue #31482 (MTP startup abort): https://github.com/ggml-org/llama.cpp/issues/31482
24. llama.cpp PR #28413 (CUDA FP8; MoE kernels deferred): https://github.com/ggml-org/llama.cpp/pull/28413
25. NVIDIA recommended recipe catalog: https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/recommended_catalog.json
26. Microsoft, Smart App Control FAQ: https://support.microsoft.com/kb/5008908
27. Microsoft, KB5083806 (OS Build 28000.1896): https://support.microsoft.com/en-us/topic/april-30-2026-kb5083806-os-build-28000-1896-preview-f56e03d6-ea3a-4fe4-a028-c7b9dbf0c441
28. Microsoft Q&A, turning Smart App Control back on: https://learn.microsoft.com/en-us/answers/questions/5744414/how-to-turn-smart-app-control-back-on
29. XDA, buying an RTX Spark laptop: https://www.xda-developers.com/things-nobody-tells-you-before-buying-an-rtx-spark-laptop/
30. Ollama v0.40.19 (release, llama.cpp pin b12734, launcher, Modelfile docs): https://github.com/ollama/ollama/releases/tag/v0.40.19 ; https://github.com/ollama/ollama/blob/v0.40.19/LLAMA_CPP_VERSION ; https://github.com/ollama/ollama/blob/v0.40.19/llm/llama_server.go ; https://github.com/ollama/ollama/blob/v0.40.19/docs/modelfile.mdx
31. LM Studio (changelog, installer, load settings, parallel requests): https://lmstudio.ai/changelog/lmstudio ; https://lmstudio.ai/download/latest/win32/arm64 ; https://github.com/lmstudio-ai/lmstudio-js/blob/main/packages/lms-kv-config/src/schema.ts ; https://lmstudio.ai/docs/app/advanced/parallel-requests
32. llama.cpp b12734 source (an iGPU disables mmap, so lazy auto resolves to off; draft type read from the GGUF): https://github.com/ggml-org/llama.cpp/blob/b12734/src/llama-model.cpp ; https://github.com/ggml-org/llama.cpp/blob/b12734/ggml/src/ggml-cuda/ggml-cuda.cu ; https://github.com/ggml-org/llama.cpp/blob/b12734/common/speculative.cpp
33. NVIDIA, CUDA 13.5 release notes (RTX Spark driver 616.41): https://docs.nvidia.com/cuda/cuda-toolkit-release-notes/index.html
34. Microsoft, Surface Laptop Ultra update history: https://support.microsoft.com/en-us/surface/updates/surface-laptop-ultra-update-history
35. Microsoft, Surface RTX Spark Dev Box update history: https://support.microsoft.com/en-us/surface/updates/surface-rtx-spark-dev-box-update-history
36. llama.cpp issue #28112 (intermittent fattn-mma-f16 init failure on Windows arm64 sm_121): https://github.com/ggml-org/llama.cpp/issues/28112
37. StorageReview, Surface Laptop Ultra for Business review: https://www.storagereview.com/review/microsoft-surface-laptop-ultra-for-business-review-rtx-spark-n1x
38. Microsoft, reading from a file view: https://learn.microsoft.com/en-us/windows/win32/memory/reading-and-writing-from-a-file-view
39. Unsloth, Flash-Next n-gram table README at the pinned commit: https://huggingface.co/unsloth/Qwen3.8-Flash-Next-GGUF/blob/f5d175de2cf7f720d45d6064019a81fcf056e986/engram/README.md
40. llama.cpp issue #31656 (DFlash2 abort at --parallel 8): https://github.com/ggml-org/llama.cpp/issues/31656
41. DeepSeek on Hugging Face: repositories by creation date (read 2026-11-28), and the V4.1-Flash-1017 and V4.1-Flash cards (benchmarks against V4-Flash-0731): https://huggingface.co/api/models?author=deepseek-ai&sort=createdAt&direction=-1 ; https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017 ; https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash
42. ISTA-DASLab, GSQ-RCO Coder GGUF card and chat template at 54229d38: https://huggingface.co/ISTA-DASLab/DeepSeek-V4.1-Flash-1017-GSQ-RCO-Coder-GGUF
43. llama.cpp b12835 source: lazy-mode resolution on an iGPU (src/llama-model.cpp:1844-1863; ggml/src/ggml-cuda/ggml-cuda.cu:407 and :4130); the `--ple`, `-lzm`, `-np` and `--reasoning-effort` options (common/arg.cpp); the server's `-np` auto (tools/server/server.cpp); deepseek41's lazily read Engram (src/models/deepseek41.cpp): https://github.com/ggml-org/llama.cpp/tree/b12835
44. llama.cpp issues #28160 and #31943 (lazy auto resolves to off on iGPUs): https://github.com/ggml-org/llama.cpp/issues/28160 ; https://github.com/ggml-org/llama.cpp/issues/31943
45. llama.cpp PR #31185 (external PLE file loading, b12233 and later): https://github.com/ggml-org/llama.cpp/pull/31185
46. ISTA Coder discussion #5 (DGX Spark: 4/5 tasks, 27–31 tok/s, over-thinking): https://huggingface.co/ISTA-DASLab/DeepSeek-V4.1-Flash-1017-GSQ-RCO-Coder-GGUF/discussions/5
47. Unsloth, DeepSeek-V4.1-Flash guide (agentic benchmarks of the Coder): https://unsloth.ai/docs/models/deepseek-v4.1-flash
48. llama.cpp issues #30944, #32367 and #31385: https://github.com/ggml-org/llama.cpp/issues/30944 ; https://github.com/ggml-org/llama.cpp/issues/32367 ; https://github.com/ggml-org/llama.cpp/issues/31385
49. moonbox-dev, DeepSeek-OCR-2 GGUF at cd260e61: https://huggingface.co/moonbox-dev/DeepSeek-OCR-2-GGUF
50. DeepSeek-OCR 2 paper (OmniDocBench v1.5, Table 1; repetition rates, Table 4): https://arxiv.org/abs/2601.20552
51. llama.cpp PR #20975 (DeepSeek-OCR 2 support) and issues #21022 and #30771: https://github.com/ggml-org/llama.cpp/pull/20975 ; https://github.com/ggml-org/llama.cpp/issues/21022 ; https://github.com/ggml-org/llama.cpp/issues/30771
52. Quantizing the same OCR decoder family in llama.cpp: https://dev.to/vimal_nakrani/i-tested-quantized-unlimited-ocr-on-mac-4-bit-was-not-the-sweet-spot-f2k
53. DeepSeek-R1-0528-Qwen3-8B: the unsloth GGUF at eb48357c, and DeepSeek's card and commit 6e8885a6: https://huggingface.co/unsloth/DeepSeek-R1-0528-Qwen3-8B-GGUF ; https://huggingface.co/deepseek-ai/DeepSeek-R1-0528-Qwen3-8B
54. llama.cpp DGX Spark benchmarks (Qwen2.5-Coder-7B Q8_0): https://github.com/ggml-org/llama.cpp/blob/b12835/benches/dgx-spark/dgx-spark.md
55. AtomicChat, DeepSeek-V4-Flash-0731 GGUF card and evaluation artifacts: https://huggingface.co/AtomicChat/DeepSeek-V4-Flash-0731-GGUF ; https://huggingface.co/datasets/AtomicChat/dsv4-eval-artifacts
56. Artificial Analysis, Ling-3.2-air: https://artificialanalysis.ai/models/ling-3-2-air
57. llama.cpp PR #27508 (Ling 3.0 Flash Q4_K_M on DGX Spark): https://github.com/ggml-org/llama.cpp/pull/27508
58. llama.cpp issues #25259, #26509 and #28132 (deepseek4): https://github.com/ggml-org/llama.cpp/issues/25259 ; https://github.com/ggml-org/llama.cpp/issues/26509 ; https://github.com/ggml-org/llama.cpp/issues/28132
59. Single-DGX-Spark llama.cpp runs of V4-Flash-0731: https://dev.classmethod.jp/en/articles/dgx-spark-deepseek-v4-flash-0731-llama-cpp/ ; https://forums.developer.nvidia.com/t/1x-dgx-spark-deepseek-v4-flash-0731-on-llama-cpp-131k-ctx-slot-19-7-tok-s-single-stream-52-tok-s-4-concurrent/379129
