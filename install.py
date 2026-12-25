"""Installs Reel Studio. Needs Python 3.10 or newer. Safe to run again: it carries on where it stopped.

  python install.py                    the studio itself: page, edit, captions, sound, watching (no graphics card needed)
  python install.py --engine           also the engine that draws and films (NVIDIA card, Git, about 10 GB)
  python install.py --models all       the models: film 31 GB, pictures 23 GB, music 10 GB   (or: film, pictures, music; add --best for the finer film model)
  python install.py --use-engine C:/path/ComfyUI     use a ComfyUI you already have (it needs the ComfyUI-GGUF add-on)
  python install.py --to D:/reel-studio              copy the studio there first and install it there
  python install.py --models-dir D:/reel-models      keep the big files on another drive
  python install.py --check            what is here and what is missing
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
HF = "https://huggingface.co"
LTX = f"{HF}/unsloth/LTX-2.5-GGUF/resolve/main"
QWEN = f"{HF}/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files"
# folder, address, size in bytes. The size is checked, so a broken download is never used.
MODELS = {
    "film": [("vae", f"{LTX}/vae/ltx-2.5-audio-vae-bf16.safetensors", 364866540),
             ("latent_upscale_models", f"{LTX}/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors", 995778752),
             ("vae", f"{LTX}/vae/ltx-2.5-video-vae-conv-bf16.safetensors", 1452269922),
             ("text_encoders", f"{HF}/comfyicu/LTX-2.5/resolve/main/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", 15372971786),
             ("unet", f"{LTX}/distilled/ltx-2.5-22b-distilled-Q4_K_M.gguf", 13584703872)],
    "pictures": [("vae", f"{QWEN}/vae/qwen_image_vae.safetensors", 253806246),
                 ("loras", f"{HF}/lightx2v/Qwen-Image-Edit-2511-Lightning/resolve/main/Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors", 849608296),
                 ("text_encoders", f"{QWEN}/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors", 9384670680),
                 ("unet", f"{HF}/unsloth/Qwen-Image-Edit-2511-GGUF/resolve/main/qwen-image-edit-2511-Q4_K_M.gguf", 12842830432)],
    "music": [("checkpoints", f"{HF}/Comfy-Org/ace_step_1.5_ComfyUI_files/resolve/main/checkpoints/ace_step_1.5_turbo_aio.safetensors", 10025478736)],
}
BEST_FILM = ("unet", f"{LTX}/distilled/ltx-2.5-22b-distilled-Q8_0.gguf", 22779666816)
TORCH = "https://download.pytorch.org/whl/cu130"
COMFY = "v0.47.0"          # the version these recipes were tested with
SKIP = shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "projects", "engine", "models", "venv", "watched", "config.json", "queue.json", "times.json", "*.log")


def run(*args, cwd: Path = HERE) -> None:
    print("  " + " ".join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def python_in(folder: Path) -> Path:
    return folder / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def venv(folder: Path) -> Path:
    if not python_in(folder).exists():
        run(sys.executable, "-m", "venv", folder)
    return python_in(folder)


def settings(**changes) -> dict:
    sys.path.insert(0, str(HERE))
    from reel import config
    return config.save(**changes) if changes else config.load()


def studio() -> None:
    print("Installing the studio")
    run(venv(HERE / "venv"), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", HERE / "requirements.txt")


def ears() -> None:
    """The small model that writes down what is said (0.5 GB)."""
    print("Getting the listening model")
    run(python_in(HERE / "venv"), "-X", "utf8", "-c", "from reel import hear; hear._model()")


def engine() -> None:
    if shutil.which("git") is None:
        raise RuntimeError("Git is needed for the engine. Get it at https://git-scm.com/downloads and run this again.")
    if shutil.which("nvidia-smi") is None:
        print("  No NVIDIA card was found. The engine will install, but filming needs one.")
    print("Installing the engine")
    folder = HERE / "engine" / "ComfyUI"
    if not (folder / "main.py").exists():
        run("git", "clone", "--depth", "1", "--branch", COMFY, "https://github.com/comfyanonymous/ComfyUI.git", folder)
    if not (folder / "custom_nodes" / "ComfyUI-GGUF").exists():
        run("git", "clone", "--depth", "1", "https://github.com/city96/ComfyUI-GGUF.git", folder / "custom_nodes" / "ComfyUI-GGUF")
    py = venv(HERE / "engine" / "venv")
    run(py, "-m", "pip", "install", "-q", "torch==2.14.1", "torchvision", "torchaudio", "--index-url", TORCH)
    run(py, "-m", "pip", "install", "-q", "-r", folder / "requirements.txt", "gguf")
    settings(engine_dir=str(folder))
    link_models()


def link_models() -> None:
    """Tells the engine where the big files are."""
    c = settings()
    base = Path(c["models_dir"]).as_posix()
    (Path(c["engine_dir"]) / "extra_model_paths.yaml").write_text(
        f"reel_studio:\n  base_path: {json.dumps(base)}\n" + "".join(f"  {k}: {v}\n" for k, v in (
            ("unet", "unet"), ("diffusion_models", "unet"), ("text_encoders", "text_encoders"), ("vae", "vae"), ("loras", "loras"),
            ("checkpoints", "checkpoints"), ("latent_upscale_models", "latent_upscale_models"))), encoding="utf-8")


def fetch(folder: str, url: str, size: int) -> None:
    root = Path(settings()["models_dir"])
    final, part = root / folder / url.rsplit("/", 1)[1], root / "partial" / url.rsplit("/", 1)[1]
    if final.exists() and final.stat().st_size == size:
        print(f"  {final.name} is here")
        return
    final.parent.mkdir(parents=True, exist_ok=True)
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    free = shutil.disk_usage(root).free
    if free < size - have + 2e9:
        raise RuntimeError(f"{final.name} needs {(size - have) / 1e9:.0f} GB and {root} has {free / 1e9:.0f} GB free. Use --models-dir with a bigger drive.")
    failures, told = 0, 0.0
    while (have := part.stat().st_size if part.exists() else 0) < size:
        try:
            request = urllib.request.Request(url, headers={"Range": f"bytes={have}-", "User-Agent": "reel-studio"})
            with urllib.request.urlopen(request, timeout=60) as reply, part.open("ab") as out:
                if have and reply.status != 206:
                    raise OSError("the server would not continue the download")
                while block := reply.read(1 << 20):
                    out.write(block)
                    have += len(block)
                    if time.time() - told > 15:
                        told = time.time()
                        print(f"  {final.name}  {have / 1e9:.1f} of {size / 1e9:.1f} GB", flush=True)
            failures = 0
        except (urllib.error.URLError, OSError) as exc:
            failures += 1
            if failures > 20:
                raise RuntimeError(f"{final.name} could not be downloaded: {exc}") from exc
            print(f"  The connection dropped ({exc}); trying again", flush=True)
            time.sleep(min(60, 5 * failures))
    if part.stat().st_size != size:
        part.unlink()
        raise RuntimeError(f"{final.name} arrived with the wrong size. Run this again.")
    part.replace(final)
    print(f"  {final.name} is here")


def check() -> int:
    c = settings()
    root = Path(c["models_dir"])
    out = {"studio": python_in(HERE / "venv").exists(), "engine": (Path(c["engine_dir"]) / "main.py").is_file(), "models_dir": str(root), "missing": {}}
    for name, files in MODELS.items():
        gone = [u.rsplit("/", 1)[1] for f, u, s in files if not ((root / f / u.rsplit("/", 1)[1]).exists() and (root / f / u.rsplit("/", 1)[1]).stat().st_size == s)]
        if name == "film" and (root / "unet" / BEST_FILM[1].rsplit("/", 1)[1]).exists():
            gone = [g for g in gone if "Q4_K_M" not in g]
        if gone:
            out["missing"][name] = gone
    try:
        with urllib.request.urlopen(c["engine_url"] + "/system_stats", timeout=5) as reply:
            card = json.loads(reply.read())["devices"][0]
            out["engine_running"] = {"card": card["name"], "memory_gb": round(card["vram_total"] / 1e9)}
    except (OSError, ValueError, KeyError, IndexError):
        out["engine_running"] = False
    print(json.dumps(out, indent=1))
    return 0


def remember() -> None:
    """Writes down where the studio lives, so an AI helper finds it from any folder."""
    (Path.home() / ".reel-studio.json").write_text(json.dumps({"home": str(HERE)}), encoding="utf-8")


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--engine", action="store_true")
    ask.add_argument("--use-engine", type=Path)
    ask.add_argument("--models", nargs="+", choices=[*MODELS, "all"])
    ask.add_argument("--best", action="store_true")
    ask.add_argument("--models-dir", type=Path)
    ask.add_argument("--to", type=Path)
    ask.add_argument("--check", action="store_true")
    a = ask.parse_args()
    if sys.version_info < (3, 10):
        print("Reel Studio needs Python 3.10 or newer.")
        return 1
    if a.to and a.to.expanduser().resolve() != HERE:
        target = a.to.expanduser().resolve()
        shutil.copytree(HERE, target, ignore=SKIP, dirs_exist_ok=True)
        rest, skip = [], False
        for word in sys.argv[1:]:
            if skip or word == "--to":
                skip = word == "--to"
            elif not word.startswith("--to="):
                rest.append(word)
        return subprocess.run([sys.executable, str(target / "install.py"), *rest], cwd=target).returncode
    if a.check:
        return check()
    try:
        studio()
        if a.models_dir:
            settings(models_dir=str(a.models_dir.expanduser().resolve()))
        if a.use_engine:
            folder = a.use_engine.expanduser().resolve()
            if not (folder / "main.py").is_file():
                raise RuntimeError(f"There is no ComfyUI in {folder}.")
            settings(engine_dir=str(folder))
            if (folder / "extra_model_paths.yaml").exists():
                print("  Your ComfyUI has its own list of model folders, so it was left alone. Add this folder to it if models are not found: " + settings()["models_dir"])
            else:
                link_models()
        ears()
        if a.engine:
            engine()
        for name in (list(MODELS) if a.models and "all" in a.models else a.models or []):
            print(f"Getting the {name} models")
            for item in ([m for m in MODELS[name] if m[0] != "unet"] + [BEST_FILM] if name == "film" and a.best else MODELS[name]):
                fetch(*item)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"\nStopped: {exc}\nRun the same command again to carry on.")
        return 1
    remember()
    print(f"\nReady. The command is:  {HERE / ('reel.cmd' if sys.platform == 'win32' else 'reel.sh')} open")
    return 0


if __name__ == "__main__":
    sys.exit(main())
