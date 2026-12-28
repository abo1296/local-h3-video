# 环境准备（SETUP）

`local-h3-video` 本身只有几 KB，真正干活的是本机的 **WanGP + MiniMax H3 模型**。
本仓库**不包含** WanGP 和模型权重，需要按下面步骤自己准备。装完跑一次 `doctor` 确认。

> 所有命令以 Windows 为例；Linux/macOS 同理（注意把 `env_venv\Scripts\python.exe` 换成 `env_venv/bin/python`）。

---

## 第 1 步：安装 WanGP

WanGP（Wan2GP）是本地推理运行时，负责加载模型、跑 GPU 推理。

```bash
git clone https://github.com/deepbeepmeep/Wan2GP.git
```

推荐用官方一键安装脚本（在仓库的 `scripts` 目录）：
- Windows：`scripts\install.bat`
- Linux/macOS：`scripts/install.sh`

详细安装说明（PyTorch / CUDA / 加速内核 / 显存要求）以 WanGP 官方仓库的 README 与 `docs/INSTALLATION.md` 为准。

装好后确认这两样存在：

- `<你的 WanGP 目录>\wgp.py`
- `<你的 WanGP 目录>\env_venv\Scripts\python.exe`（WanGP 自己的虚拟环境）

然后把安装目录告诉本 skill（环境变量）：

```powershell
setx WANGP_ROOT "D:\WanGP"
setx WANGP_PYTHON "D:\WanGP\env_venv\Scripts\python.exe"
```

设置完重开终端生效。

## 第 2 步：准备 MiniMax H3 权重

**不需要手动找下载链接。** 在 WanGP 里选择模型 `minimax_h3_fl2va_pruned`（FL2VA Pruned，文生视频/首尾帧），
WanGP 会按你的硬件自动下载对应权重（HuggingFace 上的官方权重），首次加载会下载几十 GB。

下载完成后，在 `<WANGP_ROOT>` 下应能看到（文件名固定，供 `doctor` 检查）：

| 文件 | 大小（实测） | 必需 |
|---|---|---|
| `ckpts/MiniMax-H3-FL2VA-pruned_rank8_int8_convrot.safetensors` | 约 21GB | ✅ 默认模型主权重 |
| `ckpts/MiniMax-H3-audio_vae_fp32.safetensors` | 约 0.6GB | ✅ 音频 VAE |
| `ckpts/minimax_h3/minimax_h3_video_vae_int8_convrot.safetensors` | 约 2.6GB | ✅ 视频 VAE |
| `ckpts/minimax_h3/minimax_h3_latent_upscaler_3d_bf16.safetensors` | 约 0.6GB | 建议 |
| `ckpts/MiniMax-H3-Ref2VA-pruned_rank8_int8_convrot.safetensors` | 约 21GB | 可选（参考生视频） |

> 如果 WanGP 的默认下载目录不同，只要保证这些相对路径在 `WANGP_ROOT` 下成立即可。

## 第 3 步：安装本 skill

```bash
git clone https://github.com/abo1296/local-h3-video.git ~/.claude/skills/local-h3-video
```

## 第 4 步（可选）：安装 jianying-editor（只有 `import` 导入剪映需要）

`import` 命令把生成的 mp4 塞进剪映草稿，依赖开源 skill **jianying-editor**：

```bash
git clone https://github.com/luoluoluo22/jianying-editor-skill.git ~/.claude/skills/jianying-editor
```

- 本 skill 会自动在 `~/.claude/skills/jianying-editor/scripts`（或同级目录 `../jianying-editor/scripts`）查找 `jy_wrapper.py`；
  放在别处就设置环境变量 `JIANYING_SCRIPTS=<含 jy_wrapper.py 的目录>`。
- 按 jianying-editor 的说明，**自动导出功能依赖剪映专业版 5.9（或更低版本）**，6.0+ 的弹窗会导致自动化失效。
- 不做剪映导入的话，这一步可以跳过，`generate` / `status` / `list` 都不受影响。

## 第 5 步：体检

```bash
cd ~/.claude/skills/local-h3-video
python scripts/h3_bridge.py doctor
```

输出全 PASS/WARN 即可（`jianying-editor` 未安装会是 INFO，不影响出片）。
`FAIL` 项按提示修：通常是 `WANGP_ROOT` / `WANGP_PYTHON` 没设对，或权重还没下载完。

## 常见问题

| 现象 | 处理 |
|---|---|
| `doctor` 报 `WANGP_ROOT 不存在` | 设置环境变量 `WANGP_ROOT` 指向你的 WanGP 目录，重开终端 |
| `WANGP_PYTHON 不存在` | 指向 WanGP 自带的 `env_venv/Scripts/python.exe`（不是系统 Python） |
| 缺 `MiniMax-H3-FL2VA...safetensors` | 在 WanGP 里选一次 `minimax_h3_fl2va_pruned` 触发自动下载 |
| `nvidia-smi` 找不到 / 没有 NVIDIA GPU | 本地 H3 需要 NVIDIA 显卡；AMD/无卡只能走云端模型 |
| 显存不足（CUDA out of memory） | 关掉其他占显存的程序；降低分辨率/时长；或换更大显存显卡 |
| `import` 报 `JianYing wrapper not found` | 按第 4 步安装 jianying-editor 或设置 `JIANYING_SCRIPTS` |
| 生成很慢 | 正常：实测 15 秒 480p/20 步约 28 分钟，首次还要加载 21GB 权重 |

更多命令用法见 [README.md](README.md) 与 [SKILL.md](SKILL.md)。
