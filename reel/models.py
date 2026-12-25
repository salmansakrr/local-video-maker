"""Every model the studio can use, and which ones suit a computer. The installer, the page and the guide all read this one list.

Proof says how sure we are:
  tested     we ran it ourselves on such a computer
  reported   other people measured it and wrote it down (links in MODELS.md)
  untested   it should work by its size, nobody we know of has shown it
"""
from __future__ import annotations

HF = "https://huggingface.co/"
COMFY = "v0.47.0"          # the version of ComfyUI these recipes were tested with
# The exact version of each collection. Newer uploads are not used until somebody has tried them and changed the line here.
VERSION = {
    "comfyicu/LTX-2.5": "1026e00f808dbd9601911479b22d65b760737dc8",
    "unsloth/LTX-2.5-GGUF": "ac3c540c6025903784336e99b2dc179385c4c3b7",
    "joeygambino/LTX-2.5-Quantized": "00f505424717d526f7b00f51c415de789c3f661c",
    "Comfy-Org/Qwen-Image-Edit_ComfyUI": "f68ace85e60b4a02a323e394253731947657b7d2",
    "unsloth/Qwen-Image-Edit-2511-GGUF": "52838251db242ddd8e8d0118de36c71006d7c397",
    "lightx2v/Qwen-Image-Edit-2511-Lightning": "107d238d68b8387e32843d0b4a2e24ceb0d3ad86",
    "Comfy-Org/Qwen-Image_ComfyUI": "1f12b17be14c89b026c51a91d67c32f84bb047bc",
    "Comfy-Org/flux2-klein-4B": "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965",
    "Comfy-Org/ace_step_1.5_ComfyUI_files": "371bb1680f8c88d8c1083f6ffb6330d3d55bff76",
}


def _at(repo: str, path: str) -> str:
    return f"{repo}/resolve/{VERSION[repo]}/{path}"


# key: (folder, address, size in bytes, sha256). Both are checked, so a broken or swapped download is never used.
FILES = {
    "film_int8": ("unet", _at("comfyicu/LTX-2.5", "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"), 21504034224,
        "c4279eeff115cbeaca494bd2183e7d768c38fe85a184dc6afbb7159157c44334"),
    "film_q8": ("unet", _at("unsloth/LTX-2.5-GGUF", "distilled/ltx-2.5-22b-distilled-Q8_0.gguf"), 22779666816,
        "110f262ab19e1580613fd6d0cc9a58b91ddfd79b5dc603d137f4ba3b62a874ba"),
    "film_q4": ("unet", _at("unsloth/LTX-2.5-GGUF", "distilled/ltx-2.5-22b-distilled-Q4_K_M.gguf"), 13584703872,
        "ba40d53770314e69e88361661e55c6cc3b12a363646ba2ea53c8bcd459b66747"),
    "film_small": ("unet", _at("joeygambino/LTX-2.5-Quantized", "LTX25-distilled-DiT-comfy-w4a8.safetensors"), 12520362840,
        "7f7c0fc3f3452932c8d9dad7fe851b5361b77d4f33d2fa7f9fa2976e27ca7776"),
    "reader": ("text_encoders", _at("comfyicu/LTX-2.5", "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors"), 15372971786,
        "09a89e084de1a149c3de60cfe9dfd3e5161967eb09eea39e806fcdeffdd568de"),
    "reader_small": ("text_encoders", _at("joeygambino/LTX-2.5-Quantized", "gemma4-12b-ltx25-comfy-w4a8.safetensors"), 10604342914,
        "bdd2d205d795b9692d2beea357dd28f3c530cccadcdf88ce64f5d978e3573a68"),
    "decoder": ("vae", _at("comfyicu/LTX-2.5", "vae/ltx-2.5-video-vae-bf16.safetensors"), 1472223346,
        "847e14ca7f3355debca0cea4eaa24ac0fbcdf0061da054ac89ca638a869ddba3"),
    "decoder_light": ("vae", _at("unsloth/LTX-2.5-GGUF", "vae/ltx-2.5-video-vae-conv-bf16.safetensors"), 1452269922,
        "685b06ee3d9b2039647698fc4ea33175112462fc374e2777312c907897dfce8d"),
    "voice": ("vae", _at("unsloth/LTX-2.5-GGUF", "vae/ltx-2.5-audio-vae-bf16.safetensors"), 364866540,
        "c52733d37f6a7fb7949c3dc0fb468c6cb2169e4d836983a73babb9f0d54837a5"),
    "doubler": ("latent_upscale_models", _at("unsloth/LTX-2.5-GGUF", "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"), 995778752,
        "eb5a71fe4068ee87ccdb1c3aa635e547ca76bd2d30ae20ae889f2c325c0677e8"),
    "qwen_int8": ("unet", _at("Comfy-Org/Qwen-Image-Edit_ComfyUI", "split_files/diffusion_models/qwen_image_edit_2511_int8_convrot.safetensors"), 20499083824,
        "11b5af5ac601821d73930c84846c9a158e67177356daf927ce1c8d10f3963829"),
    "qwen_q4": ("unet", _at("unsloth/Qwen-Image-Edit-2511-GGUF", "qwen-image-edit-2511-Q4_K_M.gguf"), 12842830432,
        "07951f61941a81e236cbd4a9b6f250d49626b3ba518f260135bf2e01a87cf1c8"),
    "qwen_fast": ("loras", _at("lightx2v/Qwen-Image-Edit-2511-Lightning", "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"), 849608296,
        "22226e8d05d354bb356627d428809f5afd7819399b077238a2b70a82883a904f"),
    "qwen_reader": ("text_encoders", _at("Comfy-Org/Qwen-Image_ComfyUI", "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors"), 9384670680,
        "cb5636d852a0ea6a9075ab1bef496c0db7aef13c02350571e388aea959c5c0b4"),
    "qwen_decoder": ("vae", _at("Comfy-Org/Qwen-Image_ComfyUI", "split_files/vae/qwen_image_vae.safetensors"), 253806246,
        "a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f"),
    "klein": ("unet", _at("Comfy-Org/flux2-klein-4B", "split_files/diffusion_models/flux-2-klein-4b.safetensors"), 7751105712,
        "ec3d4e733a771f61c052fb4856c48b336c55eaf2c65487c2a1faeb9bbda7a343"),
    "klein_reader": ("text_encoders", _at("Comfy-Org/flux2-klein-4B", "split_files/text_encoders/qwen_3_4b_fp4_flux2.safetensors"), 3848213998,
        "3eab03a77adb0ee5304a4e677d5c10ac22f9049c1d7c894adca4f8bb39206ca8"),
    "klein_decoder": ("vae", _at("Comfy-Org/flux2-klein-4B", "split_files/vae/flux2-vae.safetensors"), 336211292,
        "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3"),
    "ace": ("checkpoints", _at("Comfy-Org/ace_step_1.5_ComfyUI_files", "checkpoints/ace_step_1.5_turbo_aio.safetensors"), 10025478736,
        "67b0f43aa5c51c840bd0228e6a935d8ff416ec87e5df2fc0637da17a561252bc"),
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
            return ("int8", "full", "tested"), "This is our own setup: full HD, four to eight minutes for a five-second shot on a laptop card."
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
