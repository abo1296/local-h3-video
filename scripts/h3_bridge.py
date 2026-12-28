#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Local MiniMax H3 video bridge: WanGP -> mp4 -> JianYing draft.

Design goals:
- Run WanGP headless in the background (generation can take many minutes).
- Keep every job's settings/log/output in its own folder.
- Query status with a short command instead of blocking the agent.
- Optionally import the generated mp4 into a JianYing draft.

Examples:
  python h3_bridge.py generate --prompt "雨夜街头，霓虹灯倒影" --duration 5
  python h3_bridge.py status --job "<WANGP_ROOT>\\local_h3_jobs\\20261106-..."
  python h3_bridge.py import --job "<WANGP_ROOT>\\local_h3_jobs\\20261106-..." --draft "本地H3测试"
  python h3_bridge.py import --video "<WANGP_ROOT>\\h3_out\\H3_15s_portrait_with_audio.mp4" --draft "本地H3测试"
  python h3_bridge.py list

Environment variables:
  WANGP_ROOT        WanGP install directory (default: ~/WanGP)
  WANGP_PYTHON      WanGP's own python.exe (also accepts WANGP_PY)
  WANGP_JOB_ROOT    where job folders are created (default: <WANGP_ROOT>/local_h3_jobs)
  JIANYING_SCRIPTS  folder containing jy_wrapper.py from the jianying-editor skill
"""

import argparse
import shutil
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

WANGP_ROOT = Path(os.environ.get("WANGP_ROOT") or (Path.home() / "WanGP"))
WANGP_PY = Path(
    os.environ.get("WANGP_PYTHON")
    or os.environ.get("WANGP_PY")
    or str(WANGP_ROOT / "env_venv" / "Scripts" / "python.exe")
)
WGP = WANGP_ROOT / "wgp.py"
JOB_ROOT = Path(os.environ.get("WANGP_JOB_ROOT") or str(WANGP_ROOT / "local_h3_jobs"))

# Optional JianYing import: env JIANYING_SCRIPTS, or a sibling skill installed under
# ~/.claude/skills/jianying-editor/scripts (or the same folder next to this skill).
_env_scripts = os.environ.get("JIANYING_SCRIPTS", "")
if _env_scripts:
    JIANYING_SCRIPTS = Path(_env_scripts)
else:
    _skill_dir = Path(__file__).resolve().parent.parent
    _candidates = [
        _skill_dir.parent / "jianying-editor" / "scripts",
        Path.home() / ".claude" / "skills" / "jianying-editor" / "scripts",
    ]
    JIANYING_SCRIPTS = next(
        (p for p in _candidates if (p / "jy_wrapper.py").exists()), _candidates[0]
    )

DEFAULT_MODEL = "minimax_h3_fl2va_pruned"
DEFAULT_RESOLUTION = "480x832"
FPS = 24
STILL_ACTIVE = 259


def slugify(text: str, limit: int = 40) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", text, flags=re.UNICODE).strip("_")
    return (text or "h3")[:limit]


def now_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def pid_alive(pid) -> bool:
    if not pid:
        return False
    pid = int(pid)
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def read_text(path: Path, limit: int = None) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text[-limit:] if limit else text


def tail(text: str, lines: int = 15) -> str:
    return "\n".join(text.splitlines()[-lines:])


def load_job(job_dir: Path) -> dict:
    with open(job_dir / "job.json", "r", encoding="utf-8") as f:
        return json.load(f)


def save_job(job_dir: Path, job: dict) -> None:
    with open(job_dir / "job.json", "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)


def find_latest_video(output_dir: Path):
    if not output_dir.exists():
        return None
    videos = [p for p in output_dir.glob("*.mp4") if p.is_file() and p.stat().st_size > 0]
    return max(videos, key=lambda p: p.stat().st_mtime) if videos else None


def compute_status(job: dict):
    output_dir = Path(job["output_dir"])
    log_path = Path(job["log"])
    log_text = read_text(log_path)
    video = find_latest_video(output_dir)
    alive = pid_alive(job.get("pid"))
    if video and (not alive or "Queue completed" in log_text or "Task 1 completed" in log_text):
        status = "completed"
    elif not alive:
        status = "failed" if ("Traceback" in log_text or "Error" in log_text) else "finished_no_video"
    else:
        status = "running"
    return status, video, alive, log_text


def build_settings(args) -> dict:
    frames = max(4, int(round(float(args.duration) * FPS)))
    settings = {
        "model_type": args.model,
        "prompt": args.prompt,
        "resolution": args.resolution,
        "video_length": frames,
        "seed": args.seed,
        "num_inference_steps": args.steps,
    }
    if args.negative_prompt:
        settings["negative_prompt"] = args.negative_prompt
    if args.name:
        settings["output_filename"] = args.name
    if args.start_image:
        start = Path(args.start_image).expanduser().resolve()
        if not start.exists():
            raise SystemExit(f"start image not found: {start}")
        settings["image_start"] = str(start)
    if args.end_image:
        end = Path(args.end_image).expanduser().resolve()
        if not end.exists():
            raise SystemExit(f"end image not found: {end}")
        settings["image_end"] = str(end)
    return settings


def cmd_generate(args) -> int:
    if not WANGP_PY.exists():
        raise SystemExit(f"WanGP python not found: {WANGP_PY}")
    if not WGP.exists():
        raise SystemExit(f"WanGP entry not found: {WGP}")

    job_root = Path(args.job_root).expanduser().resolve() if args.job_root else JOB_ROOT
    job_dir = job_root / f"{now_id()}_{slugify(args.name or args.prompt)}"
    output_dir = job_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = build_settings(args)
    settings_path = job_dir / "settings.json"
    settings_path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")

    cmd = [
        str(WANGP_PY),
        str(WGP),
        "--process",
        str(settings_path),
        "--output-dir",
        str(output_dir),
    ]
    if args.dry_run:
        cmd.append("--dry-run")

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    if args.dry_run:
        print("Running dry-run validation...")
        proc = subprocess.run(
            cmd,
            cwd=str(WANGP_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=300,
        )
        print(proc.stdout[-4000:] if proc.stdout else "")
        if proc.stderr:
            print(proc.stderr[-2000:])
        print(f"exit_code={proc.returncode}")
        print(f"settings={settings_path}")
        return 0 if proc.returncode == 0 else 1

    log_path = job_dir / "run.log"
    log_file = open(log_path, "w", encoding="utf-8", errors="replace")
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd,
        cwd=str(WANGP_ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=env,
        creationflags=creationflags,
    )
    log_file.close()

    job = {
        "job_id": job_dir.name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "status": "running",
        "pid": proc.pid,
        "model_type": settings["model_type"],
        "prompt": args.prompt,
        "duration_seconds": round(settings["video_length"] / FPS, 2),
        "resolution": settings["resolution"],
        "settings": str(settings_path),
        "job_dir": str(job_dir),
        "output_dir": str(output_dir),
        "log": str(log_path),
        "video": None,
    }
    save_job(job_dir, job)

    print(f"job_dir: {job_dir}")
    print(f"pid: {proc.pid}")
    print(f"status: running")
    print(f"check: python \"{Path(__file__).resolve()}\" status --job \"{job_dir}\"")
    return 0


def cmd_status(args) -> int:
    job_dir = Path(args.job).expanduser().resolve()
    job = load_job(job_dir)
    status, video, alive, log_text = compute_status(job)
    job["status"] = status
    job["video"] = str(video) if video else None
    job["updated_at"] = datetime.now().isoformat(timespec="seconds")
    save_job(job_dir, job)

    if args.json:
        print(json.dumps(job, ensure_ascii=False, indent=2))
        return 0 if status == "completed" else 1 if status in ("failed", "finished_no_video") else 2

    print(f"job: {job['job_id']}")
    print(f"status: {status}")
    print(f"pid: {job.get('pid')} ({'alive' if alive else 'exited'})")
    print(f"video: {video or '(none yet)'}")
    print(f"log: {job['log']}")
    if status in ("failed", "finished_no_video") or args.log:
        print("--- log tail ---")
        print(tail(log_text, args.lines))
    return 0 if status == "completed" else 1 if status in ("failed", "finished_no_video") else 2


def cmd_list(args) -> int:
    job_root = Path(args.job_root).expanduser().resolve() if args.job_root else JOB_ROOT
    if not job_root.exists():
        print("no jobs")
        return 0
    rows = []
    for job_dir in sorted(job_root.iterdir(), reverse=True):
        job_file = job_dir / "job.json"
        if not job_file.exists():
            continue
        try:
            job = load_job(job_dir)
        except Exception:
            continue
        status, video, _, _ = compute_status(job)
        rows.append((job_dir.name, status, job.get("duration_seconds"), job.get("prompt", "")[:50], video))
    if not rows:
        print("no jobs")
        return 0
    for job_id, status, duration, prompt, video in rows:
        print(f"{job_id}  [{status}]  {duration}s  {prompt}")
        if video:
            print(f"    {video}")
    return 0


def cmd_import(args) -> int:
    if args.video:
        video = Path(args.video).expanduser().resolve()
    else:
        if not args.job:
            raise SystemExit("provide --job or --video")
        job_dir = Path(args.job).expanduser().resolve()
        job = load_job(job_dir)
        status, latest, _, _ = compute_status(job)
        video = latest
        if not video:
            raise SystemExit(f"job has no finished mp4 yet (status={status})")

    if not video.exists() or video.stat().st_size == 0:
        raise SystemExit(f"video not found or empty: {video}")

    if not (JIANYING_SCRIPTS / "jy_wrapper.py").exists():
        raise SystemExit(f"JianYing wrapper not found: {JIANYING_SCRIPTS / 'jy_wrapper.py'}")

    if str(JIANYING_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(JIANYING_SCRIPTS))
    from jy_wrapper import JyProject

    project = JyProject(args.draft, overwrite=False)
    project.add_media_safe(str(video), args.start, track_name=args.track)
    project.save()
    print(f"draft: {args.draft}")
    print(f"video: {video}")
    return 0


REQUIRED_CKPTS = [
    ("ckpts/MiniMax-H3-FL2VA-pruned_rank8_int8_convrot.safetensors", "MiniMax H3 FL2VA 主模型（约 21GB）", True),
    ("ckpts/MiniMax-H3-audio_vae_fp32.safetensors", "H3 audio VAE", True),
    ("ckpts/minimax_h3/minimax_h3_video_vae_int8_convrot.safetensors", "H3 video VAE", True),
    ("ckpts/minimax_h3/minimax_h3_latent_upscaler_3d_bf16.safetensors", "H3 latent upscaler", False),
    ("ckpts/MiniMax-H3-Ref2VA-pruned_rank8_int8_convrot.safetensors", "H3 Ref2VA 参考生视频模型（可选）", False),
]


def cmd_doctor(args) -> int:
    """Check local prerequisites and print actionable hints (offline, read-only)."""
    fails = 0
    warns = 0

    def line(level, name, detail):
        nonlocal fails, warns
        if level == "FAIL":
            fails += 1
        elif level == "WARN":
            warns += 1
        print(f"[{level}] {name}: {detail}")

    pyver = sys.version_info
    line("PASS" if pyver >= (3, 10) else "FAIL", "Python",
         f"{pyver.major}.{pyver.minor}.{pyver.micro}" + ("" if pyver >= (3, 10) else "（需要 3.10+）"))

    line("PASS" if WANGP_ROOT.is_dir() else "FAIL", "WANGP_ROOT",
         str(WANGP_ROOT) + ("" if WANGP_ROOT.is_dir() else " 不存在；安装 WanGP 后设置环境变量 WANGP_ROOT"))
    line("PASS" if WGP.exists() else "FAIL", "wgp.py", str(WGP))
    line("PASS" if WANGP_PY.exists() else "FAIL", "WANGP_PYTHON",
         str(WANGP_PY) + ("" if WANGP_PY.exists() else " 不存在；用 WANGP_PYTHON 指向 WanGP 的 python"))

    for rel, desc, required in REQUIRED_CKPTS:
        p = WANGP_ROOT / rel
        if p.exists():
            size_gb = p.stat().st_size / (1024 ** 3)
            line("PASS", desc, f"{p} ({size_gb:.1f} GB)")
        else:
            line("FAIL" if required else "WARN", desc,
                 f"缺少 {p}（在 WanGP 里选择 minimax_h3_fl2va_pruned 模型时会自动下载）")

    jw = JIANYING_SCRIPTS / "jy_wrapper.py"
    if jw.exists():
        line("PASS", "jianying-editor（可选）", str(JIANYING_SCRIPTS))
    else:
        line("INFO", "jianying-editor（可选）",
             "未找到 jy_wrapper.py；仅 import 命令需要，可安装 jianying-editor 或设置 JIANYING_SCRIPTS")

    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            out = subprocess.run(
                [smi, "--query-gpu=name,memory.total", "--format=csv,noheader"],
                capture_output=True, text=True, timeout=15,
            ).stdout.strip().splitlines()
            if out:
                line("PASS", "GPU", " | ".join(out))
            else:
                line("WARN", "GPU", "nvidia-smi 未返回 GPU 信息")
        except Exception as exc:  # pragma: no cover - environment dependent
            line("WARN", "GPU", f"nvidia-smi 调用失败: {exc}")
    else:
        line("WARN", "GPU", "PATH 中找不到 nvidia-smi（本地 H3 需要 NVIDIA GPU，int8 约 11GB 显存起步）")

    print("\n汇总：FAIL %d / WARN %d" % (fails, warns))
    if fails:
        print("有 FAIL 项，先按提示修好再 generate。")
    return 1 if fails else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Local MiniMax H3 video bridge (WanGP -> JianYing)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_gen = sub.add_parser("generate", help="Launch a background H3 generation")
    p_gen.add_argument("--prompt", required=True)
    p_gen.add_argument("--duration", type=float, default=5.0, help="seconds (24 fps)")
    p_gen.add_argument("--resolution", default=DEFAULT_RESOLUTION, help="e.g. 480x832 or 832x480")
    p_gen.add_argument("--seed", type=int, default=42)
    p_gen.add_argument("--steps", type=int, default=20)
    p_gen.add_argument("--model", default=DEFAULT_MODEL)
    p_gen.add_argument("--negative-prompt", default="")
    p_gen.add_argument("--name", default="")
    p_gen.add_argument("--start-image", default="")
    p_gen.add_argument("--end-image", default="")
    p_gen.add_argument("--job-root", default="")
    p_gen.add_argument("--dry-run", action="store_true", help="validate settings without generating")
    p_gen.set_defaults(func=cmd_generate)

    p_status = sub.add_parser("status", help="Check a background job")
    p_status.add_argument("--job", required=True)
    p_status.add_argument("--json", action="store_true")
    p_status.add_argument("--log", action="store_true", help="always print log tail")
    p_status.add_argument("--lines", type=int, default=15)
    p_status.set_defaults(func=cmd_status)

    p_import = sub.add_parser("import", help="Import a finished mp4 into a JianYing draft")
    p_import.add_argument("--job", default="")
    p_import.add_argument("--video", default="")
    p_import.add_argument("--draft", required=True)
    p_import.add_argument("--start", default="0s")
    p_import.add_argument("--track", default="VideoTrack")
    p_import.set_defaults(func=cmd_import)

    p_list = sub.add_parser("list", help="List jobs")
    p_list.add_argument("--job-root", default="")
    p_list.set_defaults(func=cmd_list)

    p_doctor = sub.add_parser("doctor", help="Check local prerequisites (WanGP, weights, GPU, optional JianYing)")
    p_doctor.set_defaults(func=cmd_doctor)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
