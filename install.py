"""Installs Reel Studio. Needs Python 3.10 or newer. Safe to run again: it carries on where it stopped.

  python install.py --recommend        looks at this computer and says which models suit it. Installs nothing
  python install.py --auto             installs everything it recommends
  python install.py                    only the studio: page, edit, captions, sound, watching (no graphics card needed)

  --to D:/reel-studio                  copy the studio to this folder first and install it there
  --models-dir D:/reel-models          keep the big files on another drive
  --engine                             the engine that draws and films (NVIDIA card, Git, about 10 GB)
  --use-engine C:/path/ComfyUI         use a ComfyUI you already have (it needs the ComfyUI-GGUF add-on)
  --models film pictures music         only these, in the version that suits this computer   (or: all)
  --choose film=q4 pictures=klein      a version you pick yourself   (film: int8, q8, q4, small   pictures: qwen-int8, qwen-q4, klein)
  --check                              what is here and what is missing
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
sys.path.insert(0, str(HERE))

from reel import computer, config, models          # noqa: E402  (they need nothing installed)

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


def advice() -> tuple[dict, dict]:
    here = computer.look(Path(settings()["models_dir"]))
    return here, models.advise(here)


def wanted(parts: list[str], choose: dict) -> dict:
    """part -> version, from the advice for this computer unless the person picked one."""
    _, a = advice()
    out = {}
    for part in parts:
        best = (a[part] or {}).get("choice")
        if choose.get(part) or best:
            out[part] = choose.get(part) or best
        else:
            print(f"Left out {part}: " + ((a[part] or {}).get("why") or "it needs an NVIDIA card.") + f" To get it anyway use --choose {part}=...")
    return out


def present(key: str) -> bool:
    folder, _, size = models.FILES[key]
    path = Path(settings()["models_dir"]) / folder / models.filename(key)
    return path.exists() and path.stat().st_size == size


def check() -> int:
    c = settings()
    here, a = advice()
    out = {"computer": here, "studio": python_in(HERE / "venv").exists(), "engine": (Path(c["engine_dir"]) / "main.py").is_file(), "models_dir": c["models_dir"], "models": {}}
    for part, versions in models.SETS.items():
        out["models"][part] = {"recommended": (a[part] or {}).get("choice"), "ready": [v for v, s in versions.items() if all(present(f) for f in s["files"])]}
        if not out["models"][part]["ready"] and out["models"][part]["recommended"]:
            out["models"][part]["missing"] = [models.filename(f) for f in versions[out["models"][part]["recommended"]]["files"] if not present(f)]
    try:
        with urllib.request.urlopen(c["engine_url"] + "/system_stats", timeout=5) as reply:
            out["engine_running"] = json.loads(reply.read())["system"].get("comfyui_version", True)
    except (OSError, ValueError, KeyError):
        out["engine_running"] = False
    print(json.dumps(out, indent=1))
    return 0


def remember() -> None:
    """Writes down where the studio lives, so an AI helper finds it from any folder."""
    (Path.home() / ".reel-studio.json").write_text(json.dumps({"home": str(HERE)}), encoding="utf-8")


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--recommend", action="store_true")
    ask.add_argument("--auto", action="store_true")
    ask.add_argument("--engine", action="store_true")
    ask.add_argument("--use-engine", type=Path)
    ask.add_argument("--models", nargs="+", choices=[*models.SETS, "all"], default=[])
    ask.add_argument("--choose", nargs="+", default=[], metavar="PART=VERSION")
    ask.add_argument("--models-dir", type=Path)
    ask.add_argument("--to", type=Path)
    ask.add_argument("--check", action="store_true")
    a = ask.parse_args()
    choose = dict(c.partition("=")[::2] for c in a.choose)
    for part, version in choose.items():
        if version not in models.SETS.get(part, {}):
            ask.error(f"--choose {part}={version}: choose from " + ", ".join(f"{p}={v}" for p, vs in models.SETS.items() for v in vs))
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
    if a.models_dir:
        settings(models_dir=str(a.models_dir.expanduser().resolve()))
    if a.check:
        return check()
    if a.recommend:
        print(models.plain(*advice()))
        return 0
    parts = list(models.SETS) if a.auto or "all" in a.models else list(dict.fromkeys([*a.models, *choose]))
    try:
        get = wanted(parts, choose)
        studio()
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
        if a.engine or (a.auto and get and not a.use_engine and not (Path(settings()["engine_dir"]) / "main.py").is_file()):
            engine()
        if get:
            film = (advice()[1]["film"] or {}) if "film" in get else {}
            settings(use={**settings()["use"], **get}, **({"film_frame": film["frame"]} if film.get("frame") else {}))
        for part, version in get.items():
            print(f"Getting {models.SETS[part][version]['name']} ({models.size_gb(part, version):.0f} GB)")
            for key in models.SETS[part][version]["files"]:
                folder, address, size = models.FILES[key]
                fetch(folder, models.HF + address, size)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"\nStopped: {exc}\nRun the same command again to carry on.")
        return 1
    remember()
    print(f"\nReady. The command is:  {HERE / ('reel.cmd' if sys.platform == 'win32' else 'reel.sh')} open")
    return 0


if __name__ == "__main__":
    sys.exit(main())
