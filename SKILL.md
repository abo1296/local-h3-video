---
name: local-h3-video
description: 用本机 WanGP 的 MiniMax H3 模型生成视频（文生视频/首尾帧），后台运行并查询状态，可自动导入剪映草稿。当用户说“本地 H3”“WanGP 出视频”“用我本地的模型生成视频”“本地渲染视频”时使用。
---

# 本地 H3 视频桥接（WanGP → 剪映）

本技能把本机 WanGP 的 **MiniMax H3** 视频模型接到剪映草稿流程：

1. 后台调用 `wgp.py --process <settings.json>` 生成视频；
2. 自动找到生成的 mp4；
3. 可选调用 jianying-editor 的 `JyProject` 把 mp4 加入剪映草稿（需另装 `jianying-editor` skill）。

## 本地模型

- `<WANGP_ROOT>/ckpts/MiniMax-H3-FL2VA-pruned_rank8_int8_convrot.safetensors`（约 21GB）
- `<WANGP_ROOT>/ckpts/MiniMax-H3-Ref2VA-pruned_rank8_int8_convrot.safetensors`（约 21GB）
- 默认模型类型：`minimax_h3_fl2va_pruned`
- 输出带同步音频；已验证规格：14.4 秒 / 480×832 / 24fps / H.264 + AAC

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `WANGP_ROOT` | `~/WanGP` | WanGP 安装目录（含 `wgp.py`、`env_venv/`、`ckpts/`、`shared/`） |
| `WANGP_PYTHON`（或 `WANGP_PY`） | `<WANGP_ROOT>/env_venv/Scripts/python.exe` | 跑 WanGP 用的 python |
| `WANGP_JOB_ROOT` | `<WANGP_ROOT>/local_h3_jobs` | 任务目录（每条任务一个子目录） |
| `JIANYING_SCRIPTS` | 自动找同级的 `jianying-editor/scripts` 或 `~/.claude/skills/jianying-editor/scripts` | 含 `jy_wrapper.py` 的目录（需另装开源 skill jianying-editor，详见 SETUP.md） |

## 环境准备与体检

- 首次使用先看仓库里的 **`SETUP.md`**：WanGP 安装、MiniMax H3 权重（WanGP 选 `minimax_h3_fl2va_pruned` 时自动下载）、可选 jianying-editor 的完整步骤。
- 体检命令：`python scripts/h3_bridge.py doctor` —— 检查 Python、`WANGP_ROOT`、`wgp.py`、`WANGP_PYTHON`、H3 权重、GPU、可选剪映封装。有 FAIL 先按提示修好再 `generate`。

## 命令

以下命令都在本 skill 根目录（`SKILL.md` 所在目录）执行；也可写完整路径 `<skill目录>/scripts/h3_bridge.py`。

### 1. 后台生成

```bash
python scripts/h3_bridge.py generate \
  --prompt "雨夜街头，霓虹灯倒影，电影感，竖屏" \
  --duration 5 \
  --resolution 480x832 \
  --seed 42
```

参数：

- `--duration`：秒，内部按 24fps 换算成帧
- `--resolution`：竖屏 `480x832`（默认）或横屏 `832x480`
- `--steps`：默认 20；可降低加快速度
- `--start-image` / `--end-image`：首帧/尾帧图片路径
- `--name`：输出文件名
- `--job-root`：自定义本次任务目录
- `--dry-run`：只校验参数，不生成

命令会立即返回，并打印 `job_dir`、`pid` 和后续 `status` 命令。生成过程在后台跑，日志在 `job_dir/run.log`。

### 2. 查询状态

```bash
python scripts/h3_bridge.py status --job "<WANGP_ROOT>/local_h3_jobs/20261106-..."
```

状态：

- `running`：还在生成
- `completed`：已出 mp4
- `failed` / `finished_no_video`：失败，看日志尾部

（`--json` 输出机器可读结果；`--log` 总是打印日志尾部）

### 3. 导入剪映草稿

```bash
python scripts/h3_bridge.py import \
  --job "<WANGP_ROOT>/local_h3_jobs/20261106-..." \
  --draft "本地H3测试"
```

也可以直接导入已有视频：

```bash
python scripts/h3_bridge.py import \
  --video "<WANGP_ROOT>/h3_out/H3_15s_portrait_with_audio.mp4" \
  --draft "本地H3测试"
```

导入后重启剪映（或进入旧草稿再退出）即可看到新草稿。

### 4. 列出任务

```bash
python scripts/h3_bridge.py list
```

## 使用建议

- **耗时**：实测 15 秒 480p / 20 步约 **28 分钟**；5 秒大约同比例缩短，但仍需几分钟加载 21GB 模型。
- 生成前尽量关闭其他占显存的程序（游戏、ComfyUI、另一个 WanGP）。
- 每次 CLI 生成都会重新加载模型；要批量生成很多条，建议改用 WanGP 的 Python API 让模型常驻，或跑一个包含多条任务的队列。
- 本地 H3 适合隐私、批量、长时间渲染；要快速预览或更高分辨率，用云端视频模型。

## 失败排查

1. 看 `job_dir/run.log` 尾部（或 `status --log`）；
2. 确认 `<WANGP_ROOT>/env_venv/Scripts/python.exe` 和 `<WANGP_ROOT>/wgp.py` 存在（或用 `WANGP_ROOT` / `WANGP_PYTHON` 指对）；
3. 确认显存足够；H3 int8 需要约 11GB 显存起步；
4. `--dry-run` 可先验证 settings 是否能被 WanGP 接受。
