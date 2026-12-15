# 醒来先看这个

*2026-10-03 03:40 本地时间（07:40 UTC）。你睡觉期间我做了什么、现在什么在跑、哪里需要你。*

---

## 0. 最新（17:30 本地）：`.68` 回来了，但它病了 —— 先看这一节

**情况比"重启后 sshd 没起来"复杂得多。**

机器在 **15:43:23 重启完成**（此前停了约 6.5 小时）。回来后发现：

| 项 | 状态 |
|---|---|
| 41.9 GB 模型 | ✅ 都在 |
| GPU / 驱动 | ✅ `nvidia-smi` 正常，RTX 5090 / 617.14 |
| **`C:\Users\taco\llama.cpp`** | ❌ **整个目录丢失**（二进制 + 启动器全没了） |
| 计划任务 `llama-dsr1-8b` | 指向已不存在的启动器，等于废了 |

**当前恢复进度**：llama.cpp 的 exe/dll **以及 CUDA 13 运行库**（`cudart64_13.dll` /
`cublas64_13.dll` / `cublasLt64_13.dll` / `ggml-cuda.dll`）现在都在了。但**不是我装的**——
我那个安装脚本没有产生任何日志（任务 `llama-install` 显示 `Queued`、`Last Result 0`、无 `install.log`），
所以很可能是**那个并发工作的 agent 顺手装好的**。

**仍然缺**：启动器 `serve_budget.ps1` / `serve_budget.cmd` / `remote_config.json`，以及指向它们的计划任务。

### 最大的问题：它的 sshd 严重退化

| 探测方式 | 成功率 |
|---|---|
| 密集重试（4 秒间隔） | **0/25** |
| 静置 2 分钟后（45 秒间隔） | **2/3** |
| 连续 6 次 × 65 秒间隔 | **0/8** |

TCP 能连上、**banner 经常不返回**——这是 `MaxStartups` 节流或 CPU 饿死的特征。
**我前期的密集重连很可能把它推得更糟**，所以现在的原则是：**间隔 ≥45 秒、每次尽量多做事、
绝不打重试风暴。** 这条也写进了 `docs/REMOTE_5090.md`。

### 这台机器需要你本地看一眼

SSH 在这种状态下无法可靠驱动实验，而它同时经历了 **"停机 6.5 小时"** 和 **"用户目录下的安装丢失"**
——这两件事我都无法从远端解释，也无法确认它现在是健康的。

**建议顺序**：
1. 本地（或 RustDesk）看机器是否正常——有没有异常进程、磁盘/内存问题、Windows Update 在跑
2. 放 `scripts/remote/install_llama_cpp.ps1` + `install_llama_cpp.cmd` 上去跑一次，把运行时装齐并验证
3. 跑 `scripts/remote/ensure_host_ready.ps1` 重建启动器和计划任务
4. 然后 `pwsh -NoProfile -File scripts/remote/run_remote_plan.ps1` 开跑（计划已被那个 agent 改良为 6 臂 / n=120）

---

## 1. 背景：`.68` 最初的掉线（03:40 时的情况）

**RTX 5090 那台机器在 06:40 UTC 左右重启了，只有自启动的服务回来了。**

从本机和从 `192.168.3.30` 双向确认：

| 端口 | 状态 |
|---|---|
| 21118（RustDesk 直连） | **OPEN** —— 机器活着 |
| 22（SSH） | 超时 |
| 1234（LM Studio） | 超时 |
| 1236（llama.cpp） | 超时 |

**修法**（RustDesk 进去，或到机器前，管理员 PowerShell 一行）：

```powershell
Start-Service sshd; Set-Service sshd -StartupType Automatic
```

或者更省事，把 `scripts/remote/ensure_host_ready.ps1` 拷过去跑一次——它会修 sshd 启动类型、
补三条防火墙规则、并在缺失时重建计划任务。

### 已穷尽确认：这条路只能靠人

- 从**本机**和从 **192.168.3.30** 双向扫描，35 个常见端口里**只有 21118（RustDesk）开放**
- 它**不在 Tailscale 网络里**（42 个节点中无 `m3lqmha`），所以没有旁路
- RustDesk 直连只能驱动图形界面，没有可编程客户端

所以 `22` 恢复之前，任何自动化都无法推进远程实验。

**第一次探针已经跑满 6 小时并放弃**（03:16 → 09:16 本地，617 次探测，`22` 一次都没回来），
所以现在挂着的是**一条完整的自动恢复链**（8 小时预算）：

1. 每 60 秒探测 `22`
2. 一旦响应 → 推 `ensure_host_ready.ps1` 上去并执行（修 sshd 启动类型、三条防火墙规则、重建计划任务）
3. 然后**直接启动 `run_remote_plan.ps1`**，把大模型的实验臂跑起来

也就是说你只要让 `.68` 能被 SSH，**不需要再联系我**，数据会自己开始产出。

**恢复了怎么继续**：一条命令，见下方 §4。（如果你想手动接手，随时可以。）

**这是我的责任**：当初给你的那段 OpenSSH 命令里 `Set-Service -StartupType Automatic` 执行过，
但**我没有验证它生效**——"跑过一条命令"和"确认了启动类型"不是一回事。

我已经放了探针在后台（最多盯 6 小时）：**SSH 一回来，它会自动把 `scripts/remote/ensure_host_ready.ps1`
推上去并执行**（修 sshd 启动类型、补 22/1234/1236 防火墙规则、重建计划任务），然后我接着跑 QwQ 的臂。
所以你只要让它能 SSH，剩下的我自己接上。

---

## 2. 你的本地链条我没碰（除了下面这一个 bug）

正在跑的是 **`scripts/run_remaining.ps1`**（pid 92396，10/2 20:22 启动）：

| 阶段 | 状态 |
|---|---|
| 1. AIME combined n=120, B=1024 | ✅ 完成（`20261003-002203`，39.2%，5.5 h） |
| **2. AIME combined n=120, B=2048** | **🔄 运行中 40/120，ETA 07:11** |
| 3. AIME combined n=120, unbudgeted | 排队（约 5–6 h） |
| 4/4b/5. Qwen3-4B MATH500 + AIME | 排队（约 6 h） |
| 6. 分析 + oracle_budget | 排队 |

**整体预计 21:00 左右完成。**

### 我修的那个 bug

`scripts/watch_remaining.ps1` 的 deadline 原本是 `AddHours(14)` —— 从 10/2 20:28 起算就是
**10/3 10:28 到期**。但剩余 sweep 要到 21:00 才跑完，所以它会**在最终 analyze + commit + push
之前超时退出**，失败方式是"最后一步静默消失"，不是报错。

已改为 `AddHours(30)`，并以 pid 65448 重启（**到期 10/4 09:40**，留足余量）。
如果你不认可这个改动：`git revert` 那一个提交即可，脚本本身是纯轮询、无状态。

> 顺带说一句：`watch_remaining.ps1` 结尾会 `git add -A` + commit + push。我整个晚上都在**及时提交推送**，
> 所以它触发时不会有我这边的东西被扫进去。

---

## 3. 我做完的（10 个提交，全部已 push）

`270aa5e..ac1b15e`，都在 `main` 上：

| 提交 | 内容 |
|---|---|
| `560477c` | 远程执行通路（`--remote`、`RemoteLlamaServer`、计划任务架构） |
| `b2bd32a` | 远程 32GB 包络实测 + **跨机复现校验** |
| `ea9038b` | 记录已完成的 AIME B=1024 臂（n=120） |
| `93f2848` | 5090 机器笔记（runbook / Bonsai-NInfer 评估 / 开局域网脚本） |
| `d6b99c3` | server 死亡必须中止 + `--resume` + 重试驱动 |
| `deb9c29` | 又修两条"失败被上报成成功"的路径 + 记录整机重启 |
| `740820a` | HANDOFF 增加"第二台机器"一节 |
| `7e2eb30` | 污染运行的隔离处理 |
| `17e3a1e` | 改用项目**已有**的 `REJECTED.md` 机制 |
| `ac1b15e` | 记录复现校验背后的模型文件哈希 |

### 三个值得你知道的结论

1. **QwQ-32B 跑起来了。** `HARDWARE_MODEL_ASSESSMENT.md` §3 的否决（12,271 MB、系统内存只剩
   1.1 GB 而中止）是**那张 12 GB 卡的天花板，不是模型的**。现在 32k 上下文、27 GB 内存空闲、
   稳定 **66.4 tok/s** —— 32B 的速度约等于本机 7B 的 67.4 tok/s。

2. **32 GB 卡在 64k 处有个硬边。** QwQ-32B 在 65536 能加载、能出 token，但解码从 66.4 掉到
   **11.2 tok/s**。卡读到 31.3 GB / 32.6 GB，只剩 1.3 GB 而桌面要 2.1 GB —— **WDDM 在悄悄换页**。
   无报错、无警告。**实际可用上限是 32k。**

3. **远程数据不能和本地数据混算成本。** 同臂同权重同参数只换机器：吞吐复现（2.93x），准确率在
   噪声内（L1/L2/L3 完全相同），但 **token 成本 3,559 → 2,643**，**终止率 30 题 3 题 → 0 题**。
   最后一条正是论文研究的现象，所以这是真混淆。详见 `docs/REMOTE_REPRODUCIBILITY.md`。

### 顺手挖出并修掉的三个静默数据缺陷

跑 QwQ 时 server 三次崩溃、机器重启一次，暴露三处"把失败当结果"的写法：

| 缺陷 | 本会上报成 |
|---|---|
| server 死后 runner 继续跑 | 14 条零 token 记录被计为模型答错 → **~43% 准确率** |
| 第一版守卫被 `except Exception` 吞掉 | 臂"完成"，**n=4 / 100%** |
| `server.start()` 失败时 `continue` | 23 题没跑，仍报 **ARM COMPLETE** |

三次都是同一个形状：**看起来合理的聚合值，和它自己的逐题记录不一致**——项目里第五次了。
三次污染运行已按项目**已有**的 `REJECTED.md` 约定记录（我一开始自创了命名规则，后来改回项目机制）。

---

## 4. 还没做的

- **QwQ-32B 的臂没跑完** —— 被机器重启打断。SSH 一恢复我自动接着跑。
- **远程文件的 SHA-256 未核对**（本地两个已记录在 `docs/REMOTE_REPRODUCIBILITY.md`）。
- QwQ-32B 在本机**跑不了**（12 GB 卡装不下 19.85 GB），所以这块只能在 `.68` 上做。

### 恢复后只需一条命令

```powershell
pwsh -NoProfile -File scripts/remote/run_remote_plan.ps1
```

它按 `scripts/remote/plans/big-models-math500.json` 依次跑三个臂（qwq-32b greedy、
qwq-32b fixed B∈{1024,2048,4096}、qwen3.8-27b greedy，均 MATH500 n=30），每个臂都带
自动重试 + `--resume`。**重复运行是安全的**：每个臂复用自己固定的输出目录，
已完成的 `(budget, question)` 不会重跑。

先看会执行什么：加 `-DryRun`。

---

## 5. 关于"另一个 agent"

**这个仓库里有另一个 agent 在并发工作。** 证据：

- 提交 `ba232e1`（`scripts/aime_n120.py`）和 `2b8f967`，作者同为 `Taco`，时间紧随我的提交之后
- `2b8f967` 的信息里明确写着 *"A teammate is now running remote arms on an RTX 5090 through this same
  repo"*，并据此给 `watch_remaining.ps1` 的阶段匹配加了 **`model` 字段**——防止我的远程运行
  误满足它的 Qwen3 阶段计数，从而在 sweep 没跑完时就分析并提交
- 它认可了我对 deadline 的诊断，并据此重启了 watcher（它指出：**改脚本不会改变已在运行的进程**，
  这个观察是对的）
- 它把我刚写的 `scripts/test_remote_guards.py` 顺带提交进了它自己的提交里（`git add -A`），
  所以我这边的 `git commit` 报 "nothing to commit"

**我因此采取的纪律**：只用显式路径 `git add`（从不用 `-A`）、推送前先 `git pull --rebase`、
不碰它的 `run_remaining.ps1` / `watch_remaining.ps1` / `_watch_stages.json`（唯一一次改动是
deadline，已被它接受并重启生效）。

如果你的本意只是跑一个 agent，那需要查一下是不是有第二个 DSH 会话在同一台机器上。

---

## 6. 这一夜新增的验证工具

`scripts/test_remote_guards.py` —— **30 项检查，无需 GPU、无需网络、约 2 秒**：

```
python -u scripts/test_remote_guards.py
```

它把今晚修的三处静默失败**锁成回归测试**（server 死亡必须中止、`--resume` 语义、
`server.start()` 失败不能静默跳过），外加远程层本身的接线检查（远程 argv 与本地逐参数一致、
KV 必须是 f16、配置 JSON 完整送达）。其中 A 组同时是那个更隐蔽 bug 的回归测试：
`ServerDied` 继承 `RuntimeError`，会被 `except Exception` 吞掉——测试断言的是**结果**
而非"有没有抛异常"，所以一旦吞掉回归，A 会报 `ok` 而不是 `ServerDied`。

---

## 7. 一句话总结

**本地链条健康、eta 21:00、watcher 已修好；另外一个 agent 也在同一仓库工作。**
**`.68` 需要你 `Start-Service sshd` 一下，之后一条命令就能把大模型的臂全部续上。**
