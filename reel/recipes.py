"""The three jobs the engine (ComfyUI) can do for us: draw a picture, film a shot, play a piece of music.

Models, all run on your own card:
  pictures  Qwen-Image-Edit 2511 with the 4-step Lightning LoRA, or FLUX.2 klein 4B on small cards   (both Apache 2.0)
  film      LTX-2.5: picture, voice and lips in one pass          (LTX community licence, see THIRD_PARTY.md)
  music     ACE-Step 1.5 turbo                                    (MIT)
Which files are used is decided in models.py and engine.py.
"""
from __future__ import annotations

FPS = 24
PICTURE_SIZE = {"tall": (928, 1648), "wide": (1648, 928), "square": (1248, 1248)}
FILM_SIZE = {"full": {"tall": (1088, 1920), "wide": (1920, 1088), "square": (1088, 1088)},      # multiples of 64: it is filmed at half size first
             "hd": {"tall": (704, 1280), "wide": (1280, 704), "square": (704, 704)}}
ROUGH = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"
FINE = "0.85, 0.7250, 0.4219, 0.0"
ALWAYS_AVOID = "subtitles, captions, text, watermark, logo, cartoon, video game, ugly"

def node(kind: str, **inputs) -> dict:
    return {"class_type": kind, "inputs": inputs}


def loader(name: str) -> dict:
    return node("UnetLoaderGGUF", unet_name=name) if name.endswith(".gguf") else node("UNETLoader", unet_name=name, weight_dtype="default")


def picture(words: str, refs: list[str], seed: int, shape: str, tag: str, files: dict) -> dict:
    """One still. `refs` are pictures already in the engine: faces and places are kept from them."""
    if "fast" not in files:
        return light_picture(words, refs, seed, shape, tag, files)
    w, h = PICTURE_SIZE[shape]
    g = {"unet": loader(files["model"]),
         "lora": node("LoraLoaderModelOnly", model=["unet", 0], lora_name=files["fast"], strength_model=1.0),
         "attention": node("ModelAttentionBackend", model=["lora", 0], attention="pytorch attention"),          # with SageAttention this model draws black
         "shift": node("ModelSamplingAuraFlow", model=["attention", 0], shift=3.1),
         "norm": node("CFGNorm", model=["shift", 0], strength=1.0),
         "clip": node("CLIPLoader", clip_name=files["reader"], type="qwen_image"),
         "vae": node("VAELoader", vae_name=files["decoder"]),
         "empty": node("EmptySD3LatentImage", width=w, height=h, batch_size=1)}
    images = {}
    for n, ref in enumerate(refs, 1):
        g[f"load{n}"] = node("LoadImage", image=ref)
        g[f"fit{n}"] = node("ImageScaleToTotalPixels", image=[f"load{n}", 0], upscale_method="lanczos", megapixels=1.0, resolution_steps=1)
        images[f"image{n}"] = [f"fit{n}", 0]
    g["words"] = node("TextEncodeQwenImageEditPlus", clip=["clip", 0], prompt=words, vae=["vae", 0], **images)
    g["none"] = node("ConditioningZeroOut", conditioning=["words", 0])
    g["draw"] = node("KSampler", model=["norm", 0], seed=seed, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple",
                     positive=["words", 0], negative=["none", 0], latent_image=["empty", 0], denoise=1.0)
    g["decode"] = node("VAEDecode", samples=["draw", 0], vae=["vae", 0])
    g["save"] = node("SaveImage", images=["decode", 0], filename_prefix=f"reel/{tag}")
    return g


def light_picture(words: str, refs: list[str], seed: int, shape: str, tag: str, files: dict) -> dict:
    """The same with FLUX.2 klein 4B, as in ComfyUI's own template."""
    w, h = PICTURE_SIZE[shape]
    g = {"unet": loader(files["model"]), "clip": node("CLIPLoader", clip_name=files["reader"], type="flux2"), "vae": node("VAELoader", vae_name=files["decoder"]),
         "words": node("CLIPTextEncode", clip=["clip", 0], text=words), "none": node("ConditioningZeroOut", conditioning=["words", 0])}
    yes, no = ["words", 0], ["none", 0]
    for n, ref in enumerate(refs, 1):
        g[f"load{n}"] = node("LoadImage", image=ref)
        g[f"fit{n}"] = node("ImageScaleToTotalPixels", image=[f"load{n}", 0], upscale_method="lanczos", megapixels=1.0, resolution_steps=16)
        g[f"seen{n}"] = node("VAEEncode", pixels=[f"fit{n}", 0], vae=["vae", 0])
        g[f"yes{n}"], g[f"no{n}"] = node("ReferenceLatent", conditioning=yes, latent=[f"seen{n}", 0]), node("ReferenceLatent", conditioning=no, latent=[f"seen{n}", 0])
        yes, no = [f"yes{n}", 0], [f"no{n}", 0]
    g |= {"noise": node("RandomNoise", noise_seed=seed), "sampler": node("KSamplerSelect", sampler_name="euler"), "sigmas": node("Flux2Scheduler", steps=4, width=w, height=h),
          "guide": node("CFGGuider", model=["unet", 0], positive=yes, negative=no, cfg=1.0), "empty": node("EmptyFlux2LatentImage", width=w, height=h, batch_size=1),
          "draw": node("SamplerCustomAdvanced", noise=["noise", 0], guider=["guide", 0], sampler=["sampler", 0], sigmas=["sigmas", 0], latent_image=["empty", 0]),
          "decode": node("VAEDecode", samples=["draw", 0], vae=["vae", 0]), "save": node("SaveImage", images=["decode", 0], filename_prefix=f"reel/{tag}")}
    return g


def film(words: str, avoid: str, seconds: int, shape: str, seed: int, files: dict, tag: str, start: str = "", end: str = "", frame: str = "full") -> dict:
    """One shot with its voice. Filmed at half size, doubled, then refined, as in ComfyUI's own LTX-2.5 template."""
    width, height = FILM_SIZE[frame][shape]
    length = seconds * FPS + 1
    g = {"unet": loader(files["model"]),
         "clip": node("CLIPLoader", clip_name=files["reader"], type="ltxv", device="default"),
         "vae": node("VAELoader", vae_name=files["decoder"]), "avae": node("VAELoader", vae_name=files["voice"]),
         "pos": node("CLIPTextEncode", clip=["clip", 0], text=words), "neg": node("CLIPTextEncode", clip=["clip", 0], text=avoid),
         "cond": node("LTXVConditioning", positive=["pos", 0], negative=["neg", 0], frame_rate=float(FPS)),
         "sampler": node("KSamplerSelect", sampler_name="euler_ancestral"),
         "empty": node("EmptyLTXVLatentVideo", width=width // 2, height=height // 2, length=length, batch_size=1),
         "silence": node("LTXVEmptyLatentAudio", frames_number=length, frame_rate=FPS, batch_size=1, audio_vae=["avae", 0]),
         "upmodel": node("LatentUpscaleModelLoader", model_name=files["doubler"])}

    def fitted(name: str, source: str, w: int, h: int) -> list:
        g[f"{name}_load"] = node("LoadImage", image=source)
        g[f"{name}_fit"] = node("ImageScale", image=[f"{name}_load", 0], upscale_method="lanczos", width=w, height=h, crop="center")
        g[name] = node("LTXVPreprocess", image=[f"{name}_fit", 0], img_compression=18)
        return [name, 0]

    def one_pass(n: str, latent: list, audio: list, w: int, h: int, hold_start: float, hold_end: float, noise: int, sigmas: str) -> tuple[list, list]:
        pos, neg = ["cond", 0], ["cond", 1]
        if start:
            g[f"start{n}"] = node("LTXVImgToVideoInplace", vae=["vae", 0], image=fitted(f"first{n}", start, w, h), latent=latent, strength=hold_start, bypass=False)
            latent = [f"start{n}", 0]
        if end:
            g[f"end{n}"] = node("LTXVAddGuide", positive=pos, negative=neg, vae=["vae", 0], latent=latent,
                                image=fitted(f"last{n}", end, w, h), frame_idx=-1, strength=hold_end)
            pos, neg, latent = [f"end{n}", 0], [f"end{n}", 1], [f"end{n}", 2]
        g[f"noise{n}"] = node("RandomNoise", noise_seed=noise)
        g[f"sigmas{n}"] = node("ManualSigmas", sigmas=sigmas)
        g[f"guide{n}"] = node("LTXVDualCFGGuider", model=["unet", 0], positive=pos, negative=neg, video_cfg=1.0, audio_cfg=1.0)
        g[f"mix{n}"] = node("LTXVConcatAVLatent", video_latent=latent, audio_latent=audio)
        g[f"sample{n}"] = node("SamplerCustomAdvanced", noise=[f"noise{n}", 0], guider=[f"guide{n}", 0], sampler=["sampler", 0],
                               sigmas=[f"sigmas{n}", 0], latent_image=[f"mix{n}", 0])
        g[f"split{n}"] = node("LTXVSeparateAVLatent", av_latent=[f"sample{n}", 0])
        seen = [f"split{n}", 0]
        if end:
            g[f"crop{n}"] = node("LTXVCropGuides", positive=pos, negative=neg, latent=seen)
            seen = [f"crop{n}", 2]
        return seen, [f"split{n}", 1]

    seen, heard = one_pass("1", ["empty", 0], ["silence", 0], width // 2, height // 2, .7, .7, seed, ROUGH)
    g["double"] = node("LTXVLatentUpsampler", samples=seen, upscale_model=["upmodel", 0], vae=["vae", 0])
    seen, heard = one_pass("2", ["double", 0], heard, width, height, 1.0, 1.0, 42, FINE)
    g["decode"] = node("VAEDecodeTiled", samples=seen, vae=["vae", 0], tile_size=512, overlap=64, temporal_size=64, temporal_overlap=16)
    g["sound"] = node("LTXVAudioVAEDecode", samples=heard, audio_vae=["avae", 0])
    g["video"] = node("CreateVideo", images=["decode", 0], audio=["sound", 0], fps=float(FPS))
    g["save"] = {"class_type": "SaveVideo", "inputs": {"video": ["video", 0], "filename_prefix": f"reel/{tag}", "format": "mp4", "format.codec": "auto"}}
    return g


def music(words: str, seconds: float, bpm: int, key: str, seed: int, tag: str, files: dict) -> dict:
    return {"ckpt": node("CheckpointLoaderSimple", ckpt_name=files["model"]),
            "shift": node("ModelSamplingAuraFlow", model=["ckpt", 0], shift=3.0),
            "words": {"class_type": "TextEncodeAceStepAudio1.5", "inputs": {
                "clip": ["ckpt", 1], "tags": words, "lyrics": "[Instrumental]", "seed": seed, "bpm": bpm, "duration": float(seconds),
                "timesignature": "4", "language": "en", "keyscale": key, "generate_audio_codes": True, "cfg_scale": 2.0,
                "temperature": .85, "top_p": .9, "top_k": 0, "min_p": 0.0}},
            "none": node("ConditioningZeroOut", conditioning=["words", 0]),
            "empty": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": float(seconds), "batch_size": 1}},
            "play": node("KSampler", model=["shift", 0], seed=seed, steps=8, cfg=1.0, sampler_name="euler", scheduler="simple",
                         positive=["words", 0], negative=["none", 0], latent_image=["empty", 0], denoise=1.0),
            "sound": node("VAEDecodeAudio", samples=["play", 0], vae=["ckpt", 2]),
            "save": node("SaveAudio", audio=["sound", 0], filename_prefix=f"reel/{tag}")}
