# Bonsai 2 27B 与 NInfer：调研与适配评估

*调研日期：2026-09-26 前后。两个项目都在快速变动，下面每条结论都标了可信度。*

---

## 0. 三行结论

| | 是什么 | 能在你那台 5090 + Win10 家庭版上用吗 | 能跑你项目的模型吗 |
|---|---|---|---|
| **Bonsai 2 27B** | PrismML 的三值（ternary）27B 推理模型，5.95–7.21 GB | ⚠️ **不能进 LM Studio**，但能用 PrismML 自己的 llama.cpp Windows CUDA 版跑 | ❌ 它本身是个模型，不是运行时 |
| **NInfer** | 从零写的 C++/CUDA 单卡推理引擎，专为 RTX 5090 | ❌ 上游只有 Linux；Win10 上得走 WSL2 + 源码编译 | ❌ 只认 5 个封闭的 Qwen 制品 |

**最重要的一条**：`prism-ml/Ternary-Bonsai-2-27B-gguf` 页面上那个 `lmstudio://` 一键导入链接是 **Hugging Face 对任何 GGUF 仓库自动生成的**，不代表可用。PrismML 自己明确写了：

> Stock llama.cpp, Ollama and **LM Studio (GGUF) can't load the `PQ2_0` or `PTQ1_0` files.**
> The `F16` file loads in stock llama.cpp but produces garbled output, because it depends on
> metadata only the PrismML build applies.
> — [KNOWN_ISSUES.md](https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf/blob/main/KNOWN_ISSUES.md)

所以"Bonsai 能不能在 LM Studio 里跑"这个问题，答案是**不能**，而且是官方文档级别的确定。

---

## 1. Bonsai 2 27B（PrismML）

### 1.1 它解决了什么问题

常规 2-bit 量化（如 IQ2_XXS）会把**需要长链推理的基准打崩**，而 MMLU 这类知识题看起来还行，
所以随手一测容易漏掉。PrismML 的路子是：不做"低比特版的原模型"，而是把权重**训练成三值**
（{−1, 0, +1}）并在存储前做块状 Hadamard 旋转，把旋转折进权重本身，运行时对激活做同样变换。
代价是**必须有配套的定制 kernel**，收益是信息密度。

| | 真实 bpw | 体积 | 14 项 thinking 基准均分 | vs FP16 |
|---|---:|---:|---:|---:|
| Qwen3.8-27B FP16（底座） | 16.0 | 54 GB | 86.32 | 100% |
| Qwen3.8-27B UD-Q4_K_XL | 5.2 | 17.6 GB | 85.18 | 98.7% |
| Qwen3.8-27B IQ2_XXS | 2.16 | 7.27 GB | 72.59 | 84.1% |
| **Bonsai 2 27B** | **1.72** | **5.95 GB** | **84.78** | **98.2%** |

*以上为 PrismML 自测（模型卡，EvalScope + vLLM on H100，thinking 模式）。厂商自测，未见独立复现，按"待验证"对待。*

塌陷的位置很说明问题：IQ2_XXS 在 MMLU-Redux 还有 88.93，但 AIME26 掉到 57.50、LiveCodeBench 掉到 56.40。
Bonsai 2 在这两项是 95.83 / 90.07。**"低比特在长推理上塌陷"正是这个项目关心的现象**，值得记一笔。

### 1.2 规格

- 底座 Qwen3.8-27B，架构不变；27.36B 总参（24.35B 语言 + 2.54B embedding/LM head + 0.46B 视觉塔）
- 混合注意力：~75% 线性 / ~25% 全注意力 —— 这是 262K 上下文在单卡上还实用的原因
- 两种打包：`PTQ1_0` 5.95 GB（密排三值，1.75 bpw）/ `PQ2_0` 7.21 GB（2-bit 槽，2.13 bpw）
- 视觉塔单独一个 Q8_0 mmproj，0.63 GB，仅在图片输入时加载
- Apache 2.0
- 底座是 **Qwen 系**，不是 DeepSeek-R1 系

### 1.3 RTX 5090 实测吞吐（厂商 `llama-bench`，batch=1，无视觉塔）

| 打包 | TG128（解码） | PP512（prefill） | J/tok |
|---|---:|---:|---:|
| `PQ2_0` | **129.9 tok/s** | 3893 | 1.95 |
| `PTQ1_0` | 120.5 tok/s | 1805 | 2.15 |

对比你现在的账：RX 6700 XT + DeepSeek-R1-8B Q3_K_L 约 50–60 tok/s。

### 1.4 关键的"过度思考"证据（对项目直接相关）

模型卡和 KNOWN_ISSUES 反复在讲同一件事：**默认 `xhigh` 会想很久，想到把预算烧完**。

- "The model tends to reason at length, which costs time and tokens even when the answer is correct."
- 最常见的报告是 "Empty, cut-off or runaway output" —— 推理算进 `max_tokens`，预算在思考阶段耗尽就啥都不输出
- `reasoning_effort: "low"` **几乎不缩短**推理（实测与 `xhigh` 用掉差不多 token）
- `reasoning_effort: "high"` 直接 **HTTP 500**（模板只认 `low`/`medium`/`xhigh`）
- 少数 instruction-following 提示在 `xhigh` 下**陷入循环**不收敛

这几乎就是你 §4 里 DeepSeek-R1-8B 的行为特征，只是换了个模型。

**思考预算控制是有的**（走 llama-server，不是 LM Studio）：

```bash
# 服务端全局
./scripts/start_llama_server.sh --reasoning-budget 2048

# 每请求（顶层字段，不是 chat_template_kwargs）
{"thinking_budget_tokens": 2048, ...}
```

两个坑：
1. **`chat_template_kwargs.thinking_budget_tokens` 会被静默忽略**（模板里没有这个钩子，不报错也不生效）。必须放**请求体顶层**，或用 `--reasoning-budget`。
2. `budget = 0` **不等于关闭思考**；要关闭得发 `reasoning_effort: "none"` 且服务端保持 `--reasoning auto`。

### 1.5 在 Windows 10 家庭版上怎么跑

PrismML 直接提供 **Windows x64 CUDA 12.4 预编译包**（[llama.cpp releases](https://github.com/PrismML-Eng/llama.cpp/releases/tag/prism-b10743-adfffbe)），不需要编译。

```powershell
git clone https://github.com/PrismML-Eng/Bonsai-demo.git
cd Bonsai-demo
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\setup.ps1                          # 下二进制 + 权重（PQ2_0 + mmproj，约 7.8 GB）
.\scripts\start_llama_server.ps1     # http://localhost:8080
```

已知问题（都跟你的机器相关）：
- **CUDA 13.3 的构建在部分机器上会崩**，Windows 上用 **CUDA 12.4 版**
- **Windows CUDA 构建在部分 CPU 上起不来**（[#241](https://github.com/PrismML-Eng/llama.cpp/issues/241)），退路是 CPU-only 构建
- "RTX 5090: prebuilt Linux binaries decode erratically" —— 那是 **Linux** 预编译包的问题，绕法是自己带 `-DCMAKE_CUDA_ARCHITECTURES=120a-real` 编译；Windows 包不受这条影响
- 默认 32K 上下文**在 12 GB 卡上放不下**（demo 脚本按系统内存而非显存选上下文）—— 你的 32 GB 没这问题

### 1.6 上游化进度（决定"以后能不能进 LM Studio"）

PrismML 正在把支持拆成小 PR 合进官方 llama.cpp，**目标是官方 `Q2_0` 格式**，状态检查于 2026-09-25：

| 改动 | 状态 |
|---|---|
| CPU: F16 input to FWHT | ✅ 已合 |
| Metal: F16 input to FWHT | ✅ 已合 |
| **CUDA: F16 input to FWHT** | ⏳ **Open**（[#29096](https://github.com/ggml-org/llama.cpp/pull/29096)） |
| **CUDA: FWHT block widths > 512** | 📝 **Draft** |
| Vulkan: F16 input to FWHT | 📝 Draft |

而且官方明确说了：**这条上游化路线不承诺支持 `PQ2_0` / `PTQ1_0` 这两种打包**。
所以短期内 LM Studio 跑 Bonsai 2 27B 的希望，不在"等 LM Studio 更新"，而在"等官方 CUDA FWHT 落地 + PrismML 出 `Q2_0` 正式版"。

---

## 2. NInfer

### 2.1 是什么

[Neroued/ninfer](https://github.com/Neroued/ninfer)，Apache 2.0，从零写的 C++/CUDA 引擎，
**刻意不做通用运行时**，只支持一个封闭的制品集合，换取单卡极限吞吐。

| 制品 | 权重格式 | 体积 |
|---|---|---:|
| Qwen3.6-27B | `groupwise-int` | 16.29 GiB |
| Qwen3.6-27B | `nvfp4`（W4A4 tensor core） | 17.07 GiB |
| Qwen3.8-27B | `groupwise-int` | 16.96 GiB |
| Qwen3.8-27B | `nvfp4` | 20.02 GiB |
| Qwen3.6-35B-A3B | `groupwise-int` | 21.22 GiB |

`.ninfer` 是**自有容器格式**：不是 Transformers checkpoint，不是 safetensors，**也不是 GGUF**。
请求别的模型会被直接拒绝。

### 2.2 性能（上游在 RTX 5090 上自测）

并发 MTP3 解码，INT8 group-64 KV，CUDA Graphs，每请求 8192 token：

| 制品 | C=1 tok/s | C=8 tok/s | C8/C1 |
|---|---:|---:|---:|
| Qwen3.6-27B `groupwise-int` | 185.8 | 535.0 | 2.88× |
| **Qwen3.6-27B `nvfp4`** | **202.4** | **1,146.9** | **5.67×** |
| Qwen3.6-35B-A3B | 593.0 | **1,313.8** | 2.22× |
| Qwen3.8-27B `nvfp4` | 143.8 | 766.6 | 5.33× |

单请求：Qwen3.6-27B nvfp4 在 7,680-token 提示上 **11,191.5 prefill tok/s**、86.4 decode tok/s。

数字很漂亮，但注意：**这是 8 并发聚合吞吐**。你的实验是串行生成，该看的是 C=1 那一列，
而 C=1 的 202 tok/s 相比 Bonsai 的 129.9 tok/s 并没有代差。

### 2.3 硬性要求

- **64 位 Linux**（上游没有 Windows 构建，也没有 install target，只能从源码跑）
- **RTX 5090 (`sm_120a`)** —— 构建会拒绝其他 CUDA 架构
- NVIDIA 驱动支持 CUDA 13.1，CUDA Toolkit ≥ 13.1
- CMake ≥ 3.28，C++20 编译器，`pkg-config`
- FFmpeg 开发库（`libavformat/codec/util ≥ 60/58`，`libswscale ≥ 7`）、`libcurl ≥ 7.85`
- glibc ≥ 2.38（Ubuntu 24.04 的 2.39 满足；Ubuntu 22.04 / Debian 12 不满足）

### 2.4 思考控制 —— 这里有个硬伤

NInfer 给的是：

- `--no-thinking`（渲染层关掉思考）
- `reasoning_effort: none | low | medium | xhigh`（**改的是提示模板里的指令文本**）
- `--reasoning-stop`（自定义停止串）
- usage 里返回 `reasoning_tokens`（在 Qwen 输出解码器里数的，不是重新分词估的）

**没有 `--reasoning-budget N` 这种"想满 N 个 token 就强制收尾并注入 `--reasoning-budget-message`"的机制。**
`reasoning_effort` 是"请求模型少想点"，不是"到 N token 截断"——这两件事在你的实验里是**不同的自变量**。
唯一的近似手段是用 `--reasoning-stop` 手搓停止条件，但那没有预算语义。

对照你的项目：fixed budget forcing 的整个 sweep（B ∈ {256, 512, 1024, 2048, 4096}）靠的就是
llama.cpp 的 `--reasoning-budget`。NInfer 做不了这个 sweep。

### 2.5 能不能在 .68 上跑

| 路径 | 可行性 |
|---|---|
| Windows 原生 | ❌ 上游无 Windows 构建；`sm_120a` 也无法复用 3090 分支的 Windows 包（那是 `sm_86`） |
| WSL2 + 源码编译 | ⚠️ 理论可行。WSL2 能用 CUDA 直通，Ubuntu 24.04 满足 glibc/ffmpeg，但要装 CUDA 13.1 toolkit、CMake ≥3.28、FFmpeg 6.x 开发库，然后从源码编 302 秒（`-j128`）。Win10 家庭版支持 WSL2。 |
| 社区预编译包 | ⚠️ [coder903/ninfer](https://github.com/coder903/ninfer) 提供 `sm_120a` Linux kit（297 MB，SHA-256 校验），但**仍是 Linux**，得在 WSL2 里跑 |
| `ubuntu-gpu` (192.168.3.30) | ❌ Tesla P4，`sm_61`，7.6 GB |

### 2.6 其他限制

- 单进程绑一张卡，**无多卡、无 CPU offload、无分布式**
- 并发上限硬编码为 **8**，没有大规模连续批处理 / 优先级调度
- 一个 Engine 常驻**一个**模型；换模型要重启进程
- Vision 和 DFlash 互斥；能力在启动时冻结，后续请求无法开启

---

## 3. 对你项目的实际意义

### 3.1 直接的结论

**两个都不能替代 LM Studio 跑你现有的实验。** 你 §6 锁定的主模型是
DeepSeek-R1-0528-Qwen3-8B（Q3_K_L）和 R1-Distill-Qwen-7B：

- **NInfer 跑不了** —— 封闭制品集，只有 Qwen3.6/3.8-27B 和 35B-A3B，连 GGUF 都不是
- **Bonsai 是个模型不是运行时** —— 而且它基于 Qwen3.8-27B，跟 R1 系无关

所以打通 5090 上的 LM Studio，跑**同一个 8B GGUF**，仍然是最省事、最不破坏实验一致性的路。

### 3.2 但 5090 解锁了一件更重要的事

你 §3 把 **QwQ-32B 否决了**，理由是"12.2 GB 显存 + 只剩 1.1 GB 系统内存，机器到硬交换边缘"。
那是 **RX 6700 XT 12 GB** 的约束。**QwQ-32B Q4_K_M 是 18.5 GB**，在 32 GB 的 5090 上
可以**全层上 GPU**，16k 上下文的 KV cache 也放得下。

考虑到 §4 的核心发现是"模型不会自我终止，必须靠 token 预算 + 强制收尾"，
而 QwQ-32B 正是最典型的长时间思考模型、并且已经躺在你磁盘上——
**这可能是比 Bonsai 更直接的一次升级**，而且完全不改变你的方法论。

### 3.3 Bonsai 2 27B 值得考虑的定位

不是替代品，而是**第二个研究对象**，理由是：

1. 它**可复现地过度思考**，厂商自己把这点写进了 known issues（`low` 无效、`xhigh` 跑飞、循环）
2. 它支持 `--reasoning-budget N` 和顶层 `thinking_budget_tokens`，**你的 budget forcing 方法学可以直接搬**
3. MATH-500 98.80、AIME26 95.83，比 8B 强得多 —— 30 分钟能跑完的题量大幅增加
4. 5.95 GB 让它**连 RX 6700 XT 都能跑**，硬件门槛消失
5. 三值量化本身提供一个额外论点：低比特在长推理上塌陷，而 Bonsai 压住了

风险也要说清楚：换底座模型会让已有的 DeepSeek-R1 数字**无法直接对比**，
等于新增一条实验线，而不是替换。按你 §8 的算力账，新增一条线要先确认 deadline 余量。

### 3.4 NInfer 的定位

**这个项目用不上**，但作为一个参考点值得记住：

- 它是"**为一张特定卡手工榨干**"路线的极端样本（闭集制品 + 专用 kernel + 单卡假设）
- 1,146.9 tok/s @ C=8 说明消费级单卡在高并发下的天花板
- 但它的思考控制是**提示层**而非**预算层**，这恰好是你项目最敏感的那个维度

如果哪天要做"高并发服务"的实验，再回来看它。

---

## 4. 建议的下一步

| 优先级 | 动作 | 代价 |
|---|---|---|
| **P0** | 打通 .68 的 LM Studio 局域网 API（见 `enable-lmstudio-lan.ps1`），先跑通现有 8B 实验 | 1 分钟 |
| **P1** | 在 5090 上重测 **QwQ-32B**，更新 §3 的否决结论 | 下载已有，半小时 |
| **P2** | 用 PrismML llama.cpp Windows CUDA 12.4 版跑 **Bonsai 2 27B**，做一次 overthinking 探针（同一个 L1 题，看是否也烧完预算） | ~8 GB 下载 + 20 分钟 |
| **P3** | NInfer | 暂缓 |

---

## 5. 来源

- PrismML 发布说明：[Bonsai 2 27B: Near-Lossless Compression in a 9x Smaller Footprint](https://prismml.com/news/bonsai-2-27b)
- 模型卡：[prism-ml/Ternary-Bonsai-2-27B-gguf](https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf)（含完整基准表与吞吐表）
- **兼容性关键文档**：[KNOWN_ISSUES.md](https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf/blob/main/KNOWN_ISSUES.md)
- 运行指南：[PrismML-Eng/Bonsai-demo](https://github.com/PrismML-Eng/Bonsai-demo)
- 引擎上游：[Neroued/ninfer](https://github.com/Neroued/ninfer)（README、`docs/cli.md`、`docs/serving.md`）
- 3090 分支：[Don-Chad/ninfer-3090](https://github.com/Don-Chad/ninfer-3090)
- Linux 预编译 kit：[coder903/ninfer](https://github.com/coder903/ninfer)

### 可信度标注

| 结论 | 依据 |
|---|---|
| LM Studio 无法加载 Bonsai 2 27B | **官方文档明写**，高可信 |
| Bonsai 需要 PrismML fork | 官方文档 + 上游化状态表，高可信 |
| NInfer 仅 Linux / 仅 sm_120a | 上游 README `Requirements`，高可信 |
| NInfer 无 token 预算参数 | 通读 `docs/cli.md` + `docs/serving.md` 全部选项表，高可信 |
| Bonsai 的基准与吞吐数字 | **厂商自测**，未见独立复现，中可信 |
| NInfer 的吞吐数字 | **上游自测**，中可信 |
| Bonsai 在 5090 上的实际表现 | **未验证** —— 需要拿到卡实测 |
