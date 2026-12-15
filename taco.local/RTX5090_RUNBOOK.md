# RTX 5090 远程推理机 Runbook

*机器：`DESKTOP-M3LQMHA`。建立于 2026-10-03。*

> ⚠️ **地址是 DHCP，变过。** `.68`（10-03）→ `.70`（10-05）。用**主机名**，不要记 IP。

---

## 1. 连接

```powershell
# 首选：按主机名连（DHCP 换地址也不怕）
ssh -i "C:\Users\WANGZ\Documents\GitHub\CSE5539\taco.local\.ssh\dsh-68-ed25519" `
    -o IdentitiesOnly=yes `
    -o UserKnownHostsFile="C:\Users\WANGZ\Documents\GitHub\CSE5539\taco.local\.ssh\known_hosts" `
    taco@desktop-m3lqmha       # 当前解析到 192.168.3.70
```

- **主机指纹**：`SHA256:rgqeZHOadAbNOExmENrm0vwQCpGXCnKHMI5hgbRj5L8`
  **指纹变了就是另一台机器**——这正是 10-05 确认 `.70` 就是原来那台 5090 的依据
  （用 `ssh-keyscan -t ed25519 <host> | ssh-keygen -lf -` 取指纹）
- 账户 `desktop-m3lqmha\taco` **是管理员** → sshd 走 `C:\ProgramData\ssh\administrators_authorized_keys`（ACL 已设为 SYSTEM + Administrators）
- 公钥同时写入了 `C:\Users\taco\.ssh\authorized_keys` 作为兜底
- 私钥**不要提交**：`.gitignore` 已含 `taco.local/.ssh/`

**代码侧的地址解析顺序**（`scripts/reasoning_client.py` 的 `_remote_host()`）：

1. 环境变量 `CSE5539_REMOTE_HOST`（最高优先）
2. 主机名 `desktop-m3lqmha` **解析出的 IPv4**（`CSE5539_REMOTE_NAME` 可改）
3. 回退到最后已知 IP `192.168.3.70`

**只取 IPv4**：该名字同时解析出 4 个 IPv6 地址，而 ssh 会按顺序尝试，拿到 IPv6 会把能连变成挂起。

> 为什么密钥在工作区：DSH 沙箱在 workspace-write 模式下不允许写 `~/.ssh`。

### 一次地址变更的代价（值得记住）

10-05 用 `.68` 探测时，ping 不通、**ARP 里没有 `.68`**，我一度判断"机器关机了"。
实际是 DHCP 把它换到了 `.70`——`.68` 上确实什么都没有了。
**判别方法**：查 SSH 主机密钥指纹，而不是查 IP 或 ping（这些机器防火墙都挡 ICMP）。

---

## 2. 硬件

| 项 | 值 |
|---|---|
| GPU | **RTX 5090, 32607 MiB, sm_120 (compute 12.0)** |
| 驱动 | 617.14 |
| CPU | Intel Core Ultra 9 285K |
| RAM | 63.46 GB |
| 磁盘 | C: 3782 GB，空闲 ~3326 GB |
| 网络 | 与 `.30`/本机同 LAN；本机→`.68` SCP 实测 **~87 MB/s** |
| 系统 | Windows 10 家庭版（**用户日常桌面机**，常开 RustDesk / Taskmgr / Edge / Steam / Alienware CC） |

⚠️ 这是**日常使用的桌面机**，不是无头服务器。显存会被桌面程序占用（实测空载约 2.1–2.6 GB）。

---

## 3. 已安装的东西

### 3.1 LM Studio（原生）
- 服务在 **`:1234`**，绑定 `0.0.0.0`，防火墙已放行（LM Studio 自己的规则）
- CLI：`C:\Users\taco\.lmstudio\bin\lms.exe`（`lms ls` / `lms load` / `lms ps` / `lms server status`）
- 模型目录：`C:\Users\taco\.lmstudio\models\`

**局限**：LM Studio 的 API 不暴露 `--reasoning-budget`，**无法做 budget forcing**。
它自带的 `llama-server.exe`（2.49.0 / 2.51.0）是引擎协议二进制，不能当独立 CLI 用
（CUDA 后端直接退出，`0xC0000135` = STATUS_DLL_NOT_FOUND；`.68` 上无 CUDA toolkit）。

### 3.2 官方 llama.cpp（为 budget forcing 装的）
- 位置：**`C:\Users\taco\llama.cpp\`**
- 版本：`build 11368, commit 1fb7ef3e3`，`0.5.0-dev`，Clang 20.1.8
- 来源：`llama-b11368-bin-win-cuda-13.4-x64.zip` + `cudart-llama-bin-win-cuda-13.4-x64.zip`
  （选 **CUDA 13.4** 是因为 5090 是 sm_120，CUDA 12.4 不原生支持）
- 已验证：`--list-devices` → `CUDA0: NVIDIA GeForce RTX 5090`
- **完全 portable**：删掉 `C:\Users\taco\llama.cpp` 即卸载

---

## 4. 服务怎么起（脱离 SSH 会话）

**坑**：直接用 `Start-Process` 起的进程会随 SSH 会话结束被 sshd 杀掉（`netstat` 里会消失）。
必须走**计划任务**。

### 计划任务 `llama-dsr1-8b`

```powershell
schtasks /run   /tn "llama-dsr1-8b"     # 启动
schtasks /end   /tn "llama-dsr1-8b"     # 停止（再 taskkill llama-server.exe）
schtasks /query /tn "llama-dsr1-8b" /v /fo LIST
```

它执行 `C:\Users\taco\llama.cpp\serve_budget.cmd`（一行 shim）→ `serve_budget.ps1`，
后者**从 `remote_config.json` 读全部配置**：

```json
{ "model": "C:\\Users\\taco\\.lmstudio\\models\\...\\xxx.gguf",
  "alias": "r1-distill-7b", "ctx": 16384, "kv": "f16",
  "port": 1236, "budget": -1, "extra_args": [] }
```

**不要手工改这个文件** —— 它由 `scripts/reasoning_client.py` 的 `RemoteLlamaServer`
在每次 `start()` 时重写并 scp 过来。正确的用法是走 Python：

```powershell
python -u scripts/remote/smoke_remote.py --model r1-distill-7b --budget 1024
```

**改 budget 的流程**：`RemoteLlamaServer` 重写 JSON → `taskkill` → `schtasks /run`，
并等到 `/health` 与 `/v1/models` **同时**确认请求的 alias 已生效。
（只等 `/health` 是不够的：上一个进程慢死时它照样返回 200，客户端会在旧预算上生成，
而记录里写的是新预算。）

源文件在 `scripts/remote/`（`serve_budget.ps1` / `serve_budget.cmd` /
`remote_config.json` 模板），推送方式：

```powershell
scp -i taco.local\.ssh\dsh-68-ed25519 scripts\remote\serve_budget.ps1 taco@192.168.3.68:C:/Users/taco/llama.cpp/
```

### 实际启动参数

```
llama-server.exe
  --model  <remote_config.json 里的 model>
  --host 0.0.0.0 --port <port>
  --ctx-size <ctx> --n-gpu-layers 99 --threads 8
  --cache-type-k f16 --cache-type-v f16
  --flash-attn on --jinja --reasoning-format deepseek
  --parallel 1 --no-warmup --alias <alias>
  --reasoning-budget <budget>
```

**KV 必须是 `f16`。** `serve_primary.ps1` 里那个 `q4_0` 是**过时且已知有害**的配置：
`HANDOFF.md` §2.1 记录 `q4_0` 会让 R1-Distill-7B 输出 token salad 且永不终止。
5090 有 32 GB，没有任何理由冒这个险。`serve_budget.ps1` 会在 kv≠f16 时打 WARNING。

### 防火墙

| 端口 | 规则名 |
|---|---|
| 22 | `OpenSSH-Server-In-TCP` |
| 1234 | LM Studio 自建 |
| **1236** | **`llama.cpp server (TCP 1236)`**（我加的） |

---

## 5. 模型

| 模型 | 位置 | 大小 |
|---|---|---|
| DeepSeek-R1-0528-Qwen3-8B Q3_K_L | `.lmstudio\models\lmstudio-community\DeepSeek-R1-0528-Qwen3-8B-GGUF\` | 4,226 MB |
| DeepSeek-R1-Distill-Qwen-7B Q4_K_M | `.lmstudio\models\unsloth\deepseek-r1-distill-qwen-7b-gguf\` | 4,466 MB |
| text-embedding-nomic-embed-text-v1.5 | LM Studio 自带 | 84 MB |

两个主模型是从本机 SCP 过来的**字节一致副本**（8.7 GB / 99.5 s）。
**QwQ-32B 没传**——32 GB 显存其实放得下（18.9 GB），要跑随时可以补传。

---

## 6. 实测性能

### 吞吐（对比 6700 XT 的 50–60 tok/s）

| 场景 | 吞吐 |
|---|---|
| LM Studio `:1234`，`2+2`（366 tok 输出） | **111.7 tok/s** |
| LM Studio `:1234`，L1 代数（335 tok 输出） | **193.4 tok/s** |
| 模型加载时间 | 11.07 s（8B，16k 上下文） |
| 显存占用（单个 8B @16k） | ~4.4 GB 权重，进程 WS 4,440 MB |

### budget forcing 验证（同一 server，同一题，`max_tokens=4096`）

题目：`Let f(x)=arcsin(x). Find f(sin(3π/5)). Put the final answer in \boxed{}.`

| | `budget=-1` | `budget=256` |
|---|---|---|
| completion_tok | 4096 | 4096 |
| finish_reason | `length` | `length` |
| reasoning 字符数 | **10,083** | **725**（≈256 tok） |
| **answer 字符数** | **0** | **9,485** |
| 是否给出 `\boxed{}` | 否 | 否（正文仍跑满 cap） |

**这就是 `HARDWARE_MODEL_ASSESSMENT.md` §4 的过度思考现象在 5090 上的复现**：
不限制预算时模型烧光 4096 token 且**完全不产出答案**；预算 256 时思考被硬截断，随即产出答案。

⚠️ 注意 forced 情况下正文仍会跑满 cap——说明**光靠 budget 不足以拿到干净答案**，
这本身对你"必须 token 预算 + 强制收尾"的论点是一个直接证据。

---

## 7. 把本地 harness 指过来

`scripts/reasoning_client.py` 第 234 行本来就接受纯 URL：

```python
base_url = server_or_url.base_url if isinstance(server_or_url, LlamaServer) else str(server_or_url).rstrip("/")
```

所以只要能传 URL 的脚本，直接给 `http://192.168.3.68:1236` 即可。典型调用：

```powershell
python scripts/probe_model.py    --base-url http://192.168.3.68:1236/v1
python scripts/prompt_ablation.py --base-url http://192.168.3.68:1236/v1
python scripts/diagnose_termination.py --base-url http://192.168.3.68:1236/v1
```

**但注意**：`budget_sweep.py` / `reasoning_client.py` 的 `LlamaServer` 类会**自己 `subprocess` 启动
一个本地 llama-server**（第 147 行硬编码 `--host 127.0.0.1`）。要在 5090 上跑 sweep，要么：

1. **推荐**：改 `LlamaServer` 让它接受远程 host，或在 sweep 里对每个 B 改远程 `budget.txt` + 重启任务，再指向 `http://192.168.3.68:1236/v1`；
2. 或把 harness 整个拷到 `.68` 上跑。

---

## 8. 已知坑

1. **进程随 SSH 会话死** —— 必须用计划任务，别用 `Start-Process`。
2. **端口要单独加防火墙规则** —— Windows 防火墙默认拦截。当前 Block 规则数 = 0，需要放行 22 / 1234 / 1236。
3. **配置只在启动时读** —— `remote_config.json` 由 `RemoteLlamaServer` 重写，改完必须重启服务。
4. **LM Studio 模型会因 TTL 自动卸载** —— 若 `:1234` 返回 400，先 `lms ps` 确认，再用 `lms load` 重新加载。
5. **驱动/桌面程序吃显存** —— 空载约 1.7–2.6 GB，规划上下文时要扣掉。
6. **本机出网 HTTPS 受限** —— 从本机 `Invoke-RestMethod` 访问 GitHub/HF 会 SSL 失败；让 `.68` 去下载。
7. **`llama-server` 会中途自己死掉** —— 见 §10。
8. **这台机器会重启** —— 见 §10。

---

## 10. 事故记录：崩溃与重启（2026-10-03）

### 10.1 `llama-server` 中途退出

QwQ-32B 的三个臂里，服务器分别在**第 16、6、4 题**退出，退出码 **1**，**自身日志里没有任何报错**，
Windows 应用程序日志在同一时刻也没有记录。退出前 9 秒还以 60 tok/s 正常生成。

线索（都不与退出时刻对上，属"可疑但未证实"）：
- `llama-server.exe` 曾被 Windows Error Reporting 报 `RADAR_PRE_LEAK_64`（**内存泄漏检测**），
  但发生在退出前 40 分钟的另一进程实例上
- 系统日志有 9 条 `WHEA-Logger: A corrected hardware error`，同样早于退出
- 机器上跑着 Killer 网络套件（含 KNDBWM）、MSI Afterburner

**结论：原因未确定。** 短时使用（`fit_remote.py` 每次 1–2 分钟）从未崩溃；**持续**跑几分钟才崩。

### 10.2 整机重启

同一次会话中，`.68` 变得完全不可达：从本机和从 `192.168.3.30` 双向下，**22 / 1234 / 1236 / 3389 全部超时**，
只有 **21118（RustDesk 直连）仍然响应**。这是"机器活着、重启过、只有自启动服务回来了"的特征。

**教训（下次接入新机器时立刻做）**：
- `Set-Service sshd -StartupType Automatic` 要**验证**，不是执行了就一定生效
- 计划任务 `llama-dsr1-8b` 是用 `/sc once` 建的，**不会**开机自启；要改成 `/sc onstart` 或加触发器
- 远程 arm 必须用 `scripts/remote/run_remote_arm.ps1`：它把 `ServerDied`（含 SSH 断连）当可重试项，
  30 秒后带 `--resume` 重来，最多 20 次 —— 机器级中断也能自动恢复

### 10.3 由此修掉的三个静默数据缺陷

这次事故暴露了三处"把失败当结果"的写法，均已修复并加了注释：

| 缺陷 | 后果 |
|---|---|
| server 死后 runner 继续跑 | 9 条 `completion_tokens: 0` 记录被计为**模型答错**，臂会上报 43% 准确率 |
| `ServerDied` 被内层 `except Exception` 吞掉 | 臂"成功"结束，写出 n=4、100% 准确率的**假 summary** |
| `server.start()` 失败时 `continue` | 23 题没跑，却上报 `ARM COMPLETE`（n=7） |

三次都是同一个形状：**一个看起来合理的聚合值，和它自己的逐题记录不一致**（`HANDOFF.md` §3）。
现在 server 死亡会以 **exit 3 且不写 `summary.json`** 中止 —— 缺失的 summary 就是"这次无效"的信号。

三次污染的运行已隔离到 `results/_archive/`，目录名带 `ABORTED` / `INVALID` 后缀，
并各自补了 **`REJECTED.md`** —— 这是项目**已有的**约定（`analyze.py` 的 `load_runs()` 会跳过
任何带该文件的目录，`clean_results.py` 会负责归档）。我一开始自创了命名规则，后来改回项目机制。

同时**删除了它们的 `summary.json`**：汇总文件正是分析阶段读取的东西，留着它就等于留下一个
"看起来像结果"的东西。保留的是 `generations.jsonl`（原始思维链，供事后检视）、`metadata.json`
和 `REJECTED.md`。

---

## 11. ⚠️ 事故：我重启 sshd 把远程访问弄断了（2026-10-06 15:10）

**需要你做一件事。** 现在 `192.168.3.70` 的 **22 端口不通**，其他端口正常
（`1234` LM Studio 开着、`21118` RustDesk 开着）。机器本身是好的。

### 发生了什么

调查 banner 慢（实测 25 秒）时，我在主机上做了两件事：

1. 往 `C:\ProgramData\ssh\sshd_config` 追加了一行 `UseDNS no`（**备份在
   `C:\ProgramData\ssh\sshd_config.bak-20261006`**），因为 Windows OpenSSH 默认
   `UseDNS yes`，sshd 会在发 banner 前对客户端 IP 做反向 DNS 查询——这是 banner 慢的典型原因；
2. 执行了 `Restart-Service sshd -Force` 让配置生效。

**第 2 步是错的，而且错得很典型：`Restart-Service sshd` 会终止 sshd 的所有会话，
包括正在执行这条命令的那个会话本身。** 命令所在的会话被自己杀掉，重启流程中途中断，
服务停在 **Stopped**，没有起来。

我没有在动手前想到这一点，也没法从远端补救：事后扫描了 `135 / 139 / 445 / 3389 / 5985 /
5986 / 47001`，**全部关闭**，没有任何备用通道（无 WinRM、无 SMB、无 RDP）。
`sshd` 的启动类型是 `Automatic`，但那**只在开机时生效**，不会在失败后自动重试。

### 恢复（用 RustDesk 连 21118，或本地操作）

```powershell
# 首选：直接启动
Start-Service sshd
Get-Service sshd          # 期望 Status=Running

# 如果起不来，先看配置是否合法，再回滚
& C:\Windows\System32\OpenSSH\sshd.exe -t
Copy-Item C:\ProgramData\ssh\sshd_config.bak-20261006 `
          C:\ProgramData\ssh\sshd_config -Force
Start-Service sshd
```

**重启机器也能恢复**（`sshd` 启动类型是 Automatic）。

起来之后确认一下 `UseDNS no` 是否生效——这次实测的目的就是这个：

```powershell
Select-String -Path C:\ProgramData\ssh\sshd_config -Pattern '^\s*UseDNS'
```

### 教训

远端的"重启服务"不是原子的，而这个服务正是你唯一的入口。
**正确做法是先安排一个延迟的、脱离当前会话的恢复动作**（例如计划任务在 2 分钟后
`Start-Service sshd`），再执行重启——这样即使当前会话被切断，服务也会自己回来。
我当时没有做这个保险。

---

## 9. 回退

```powershell
# 停服务
ssh ... 'schtasks /end /tn "llama-dsr1-8b" & taskkill /IM llama-server.exe /F'
# 删计划任务
ssh ... 'schtasks /delete /tn "llama-dsr1-8b" /f'
# 删防火墙规则
ssh ... 'Remove-NetFirewallRule -DisplayName "llama.cpp server (TCP 1236)"'
# 卸 llama.cpp
ssh ... 'Remove-Item C:\Users\taco\llama.cpp -Recurse -Force'
# 卸公钥（两处）
ssh ... 'Remove-Item C:\ProgramData\ssh\administrators_authorized_keys, C:\Users\taco\.ssh\authorized_keys -Force'
```
