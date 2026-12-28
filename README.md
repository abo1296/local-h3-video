# local-h3-video

**用本机 WanGP 的 MiniMax H3 模型免费生成视频（文生视频 / 首尾帧），后台跑、随时查状态，可选自动导入剪映草稿。**

一个给 Claude Code / AI Agent 用的 skill：把「本地 H3 出视频」封装成几条命令 ——
`doctor`（环境体检）→ `generate`（后台提交）→ `status`（查进度/取 mp4）→ `import`（塞进剪映草稿）。

## 它怎么工作

```
你的 prompt / 首尾帧图
        │
        ▼
scripts/h3_bridge.py generate
        │  写 settings.json，后台启动
        ▼
WanGP（wgp.py --process settings.json）──► MiniMax H3 本地模型 ──► mp4（带同步音频）
        │                                                          │
        ▼                                                          ▼
 job 目录（job.json / run.log / output/）              status 查询 / import 进剪映草稿
```

- **不走云端、不花钱**：全部在本机 GPU 上跑。
- **后台运行**：生成可能几十分钟，命令立刻返回，之后用 `status` 查。
- **状态落盘**：每条任务一个目录（`job.json`、`settings.json`、`run.log`、`output/*.mp4`）。

## 目录结构

```
local-h3-video/
├─ SKILL.md               # 给 Agent 的完整说明（触发词、命令、参数、排查）
├─ scripts/
│  └─ h3_bridge.py        # 唯一脚本：doctor / generate / status / import / list
├─ README.md              # 本文件
├─ SETUP.md               # 环境准备：WanGP + 权重 + 可选 jianying-editor（新手先看这个）
├─ LICENSE                # 非商用许可（保留所有权利）
└─ .gitignore
```

## 安装

```bash
git clone https://github.com/abo1296/local-h3-video.git ~/.claude/skills/local-h3-video
```

Windows 也可复制到 `%USERPROFILE%\.claude\skills\local-h3-video`。
装好后在 Claude Code 里说「本地 H3」「WanGP 出视频」即可触发。

## 前置条件

本仓库**不包含** WanGP 与模型权重，它们要单独装 —— 完整步骤见 **[SETUP.md](SETUP.md)**。

| 依赖 | 必需性 | 说明 |
|---|---|---|
| [WanGP / Wan2GP](https://github.com/deepbeepmeep/Wan2GP) + MiniMax H3 权重（约 21GB 主模型） | 必需 | 本地推理运行时；`WANGP_ROOT` 指向它的安装目录。权重由 WanGP 选择模型时自动下载 |
| Python 3.10+ | 必需 | `h3_bridge.py` 只用标准库 |
| NVIDIA GPU | 必需 | 本地 H3 推理硬件（int8 约 11GB 显存起步；实测 RTX 4060 8GB 可跑低分辨率） |
| [jianying-editor](https://github.com/luoluoluo22/jianying-editor-skill) skill | 可选 | 只有 `import` 导入剪映草稿时需要；按其说明需剪映专业版 5.9 |

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `WANGP_ROOT` | `~/WanGP` | WanGP 安装目录（含 `wgp.py`、`env_venv/`、`ckpts/`） |
| `WANGP_PYTHON`（或 `WANGP_PY`） | `<WANGP_ROOT>/env_venv/Scripts/python.exe` | 跑 WanGP 的 python 解释器 |
| `WANGP_JOB_ROOT` | `<WANGP_ROOT>/local_h3_jobs` | 任务目录 |
| `JIANYING_SCRIPTS` | 自动找 `~/.claude/skills/jianying-editor/scripts` 或同级 `../jianying-editor/scripts` | 含 `jy_wrapper.py` 的目录（仅 import 用） |

## 快速开始

```bash
cd ~/.claude/skills/local-h3-video

# 0) 体检：WanGP、权重、GPU、可选剪映依赖
python scripts/h3_bridge.py doctor

# 1) 提交一个 5 秒竖屏任务（立刻返回 job_dir 和 pid）
python scripts/h3_bridge.py generate \
  --prompt "雨夜街头，霓虹灯倒影，电影感，竖屏" \
  --duration 5 --resolution 480x832 --seed 42

# 2) 查状态（running / completed / failed）
python scripts/h3_bridge.py status --job "<上一步打印的 job_dir>"

# 3) 完成后导入剪映草稿（可选，需 jianying-editor）
python scripts/h3_bridge.py import --job "<job_dir>" --draft "本地H3测试"

# 列出所有任务
python scripts/h3_bridge.py list
```

参数：`--start-image` / `--end-image` 传首/尾帧图；`--steps` 默认 20；`--dry-run` 只校验不生成。

## 耗时与限制（实测）

- 15 秒 480×832 / 20 步约 **28 分钟**；首次还要加载 21GB 权重。
- 每次 `generate` 都会重新加载模型；批量生成建议用 WanGP Python API 让模型常驻。
- 已验证输出：14.4 秒 / 480×832 / 24fps / H.264 + AAC（带同步音频）。

## 许可

自有部分采用 **非商用许可（保留所有权利）**：可免费用作个人学习、研究与非商业项目；**禁止任何商业用途**，商业授权请联系作者 @abo1296。全文见 [LICENSE](LICENSE)。
WanGP 与 MiniMax 模型、剪映均为第三方，其权利归各自作者所有；本仓库不包含它们的代码与权重。
