"""Every model the studio can use, and which ones suit a computer. The installer, the page and the guide all read this one list.

Proof says how sure we are:
  tested     we ran it ourselves on such a computer
  reported   other people measured it and wrote it down (links in MODELS.md)
  untested   it should work by its size, nobody we know of has shown it
"""
from __future__ import annotations

HF = "https://huggingface.co/"
_LTX, _LTX2, _SMALL = "unsloth/LTX-2.5-GGUF/resolve/main/", "comfyicu/LTX-2.5/resolve/main/", "joeygambino/LTX-2.5-Quantized/resolve/main/"
_QWEN, _KLEIN = "Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files/", "Comfy-Org/flux2-klein-4B/resolve/main/split_files/"

# key: (folder, address, size in bytes). The size is checked, so a broken download is never used.
FILES = {
    "film_int8": ("unet", _LTX2 + "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", 21504034224),
    "film_q8": ("unet", _LTX + "distilled/ltx-2.5-22b-distilled-Q8_0.gguf", 22779666816),
    "film_q4": ("unet", _LTX + "distilled/ltx-2.5-22b-distilled-Q4_K_M.gguf", 13584703872),
    "film_small": ("unet", _SMALL + "LTX25-distilled-DiT-comfy-w4a8.safetensors", 12520362840),
    "reader": ("text_encoders", _LTX2 + "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", 15372971786),
    "reader_small": ("text_encoders", _SMALL + "gemma4-12b-ltx25-comfy-w4a8.safetensors", 10604342914),
    "decoder": ("vae", _LTX2 + "vae/ltx-2.5-video-vae-bf16.safetensors", 1472223346),
    "decoder_light": ("vae", _LTX + "vae/ltx-2.5-video-vae-conv-bf16.safetensors", 1452269922),
    "voice": ("vae", _LTX + "vae/ltx-2.5-audio-vae-bf16.safetensors", 364866540),
    "doubler": ("latent_upscale_models", _LTX + "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors", 995778752),
    "qwen_int8": ("unet", "Comfy-Org/Qwen-Image-Edit_ComfyUI/resolve/main/split_files/diffusion_models/qwen_image_edit_2511_int8_convrot.safetensors", 20499083824),
    "qwen_q4": ("unet", "unsloth/Qwen-Image-Edit-2511-GGUF/resolve/main/qwen-image-edit-2511-Q4_K_M.gguf", 12842830432),
    "qwen_fast": ("loras", "lightx2v/Qwen-Image-Edit-2511-Lightning/resolve/main/Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors", 849608296),
    "qwen_reader": ("text_encoders", _QWEN + "text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors", 9384670680),
    "qwen_decoder": ("vae", _QWEN + "vae/qwen_image_vae.safetensors", 253806246),
    "klein": ("unet", _KLEIN + "diffusion_models/flux-2-klein-4b.safetensors", 7751105712),
    "klein_reader": ("text_encoders", _KLEIN + "text_encoders/qwen_3_4b_fp4_flux2.safetensors", 3848213998),
    "klein_decoder": ("vae", _KLEIN + "vae/flux2-vae.safetensors", 336211292),
    "ace": ("checkpoints", "Comfy-Org/ace_step_1.5_ComfyUI_files/resolve/main/checkpoints/ace_step_1.5_turbo_aio.safetensors", 10025478736),
}
_REST = ["voice", "doubler"]
SETS = {
    "film": {
        "int8": {"name": "LTX-2.5, INT8", "files": ["film_int8", "reader", "decoder_light", *_REST]},
        "q8": {"name": "LTX-2.5, Q8", "files": ["film_q8", "reader", "decoder_light", *_REST]},
        "q4": {"name": "LTX-2.5, Q4", "files": ["film_q4", "reader", "decoder_light", *_REST]},
        "small": {"name": "LTX-2.5, small", "files": ["film_small", "reader_small", "decoder_light", *_REST]}},
    "pictures": {
        "qwen-int8": {"name": "Qwen-Image-Edit 2511, INT8", "files": ["qwen_int8", "qwen_fast", "qwen_reader", "qwen_decoder"]},
        "qwen-q4": {"name": "Qwen-Image-Edit 2511, Q4", "files": ["qwen_q4", "qwen_fast", "qwen_reader", "qwen_decoder"]},
        "klein": {"name": "FLUX.2 klein 4B", "files": ["klein", "klein_reader", "klein_decoder"]}},
    "music": {"ace": {"name": "ACE-Step 1.5 turbo", "files": ["ace"]}},
}


def filename(key: str) -> str:
    return FILES[key][1].rsplit("/", 1)[1]


def size_gb(part: str, choice: str) -> float:
    return round(sum(FILES[f][2] for f in SETS[part][choice]["files"]) / 1e9, 1)


def _film(gb: int, ram: int):
    if ram < 24:
        return None, "Filming needs about 32 GB of memory (RAM). Every report we found of a small card working had that much."
    if gb >= 24:
        return ("int8", "full", "reported"), "Plenty of room. Full HD."
    if gb >= 16:
        if ram >= 31:
            return ("q8", "full", "tested"), "This is our own setup: full HD, five to seven minutes for a five-second shot on a laptop card."
        return ("small", "full", "untested"), "The card is fine, the memory (RAM) is tight, so the smaller files."
    if gb >= 8:
        if ram >= 31:
            return ("int8", "hd", "reported"), "It works by keeping part of the model in memory (RAM). Filmed at 1280 x 704, then enlarged in the edit."
        return ("small", "hd", "untested"), "Tight on both sides. Try one short shot before planning a film."
    if gb >= 6 and ram >= 31:
        return ("small", "hd", "untested"), "At the edge. Try one short shot before planning a film."
    return None, "The card is too small for filming."


def _pictures(gb: int, ram: int):
    if gb >= 24 and ram >= 31:
        return ("qwen-int8", "untested"), "The finer version of what we use."
    if gb >= 16 and ram >= 31:
        return ("qwen-q4", "tested"), "Keeps a face best. One to three minutes for a picture on our laptop."
    if gb >= 6 and ram >= 15:
        return ("klein", "reported" if gb >= 12 else "untested"), "Small and quick. It keeps a face less exactly, so look at each picture closely."
    return None, "The card is too small for drawing."


def advise(c: dict) -> dict:
    """What to install on the computer `c` (see computer.look). Plain words, honest about what nobody has tried."""
    card, ram = c["card"], c["ram_gb"]
    gb = card["gb"] if card["kind"] == "nvidia" else 0
    out = {"film": None, "pictures": None, "music": None, "notes": []}
    if card["kind"] in ("apple", "amd"):
        out["notes"].append(("Macs" if card["kind"] == "apple" else "AMD cards") + " can run some of these models, but it breaks often and we could not test it. The installer sets up the studio for editing. "
                            "If you already have a working ComfyUI, connect it with --use-engine.")
    elif card["kind"] == "none":
        out["notes"].append("No NVIDIA card was found. Editing, captions, sounds and watching all work. Bring in pictures and clips made elsewhere.")
    if gb:
        film, why = _film(gb, ram)
        out["film"] = {"choice": film[0], "frame": film[1], "proof": film[2], "why": why} if film else {"choice": None, "why": why}
        pictures, why = _pictures(gb, ram)
        out["pictures"] = {"choice": pictures[0], "proof": pictures[1], "why": why} if pictures else {"choice": None, "why": why}
        fits = gb >= 6 and ram >= 15
        out["music"] = {"choice": "ace" if fits else None, "proof": "tested" if gb >= 16 else "reported" if gb >= 12 else "untested", "why": "Makes a tune in about a minute." if fits else "The card is too small for making music."}
        if ram < 48 and film:
            out["notes"].append("While filming, close games, the browser and other video programs. Memory (RAM) is what runs out first.")
    for part in SETS:
        if out[part] and out[part].get("choice"):
            out[part] |= {"name": SETS[part][out[part]["choice"]]["name"], "gb": size_gb(part, out[part]["choice"])}
    models = sum(out[p].get("gb", 0) for p in SETS if out[p])
    out["download_gb"] = round(models + (10 if models else 0) + 1)          # the engine about 10, the studio about 1
    if c["free_gb"] < out["download_gb"] + 10:
        out["notes"].append(f"This needs about {out['download_gb'] + 10} GB of free space and {c['models_dir']} has {c['free_gb']}. Choose a bigger drive with --models-dir.")
    return out


def plain(c: dict, a: dict) -> str:
    """The same advice as a few lines a person can read."""
    card = c["card"]
    lines = [f"Your computer:  {card['name'] or 'no graphics card for this'}{', ' + str(card['gb']) + ' GB' if card['gb'] and card['kind'] == 'nvidia' else ''}  |  {c['ram_gb']} GB memory  |  {c['free_gb']} GB free", ""]
    word = {"tested": "we use this ourselves", "reported": "others report it works", "untested": "nobody has shown it yet"}
    for part, title in (("film", "Filming"), ("pictures", "Pictures"), ("music", "Music")):
        x = a[part]
        if x and x["choice"]:
            lines += [f"{title + ':':<11}{x['name']}, {x['gb']:.0f} GB ({word[x['proof']]})", f"{'':<11}{x['why']}"]
        elif x:
            lines += [f"{title + ':':<11}not on this computer. {x['why']}"]
    lines += ["Editing:   yes, on any computer"] + [f"\nNote: {n}" for n in a["notes"]]
    if any(a[p] and a[p]["choice"] for p in SETS):
        lines += [f"\nAll of it: about {a['download_gb']} GB to download.  Install it with:  python install.py --auto"]
    return "\n".join(lines)
