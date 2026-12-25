# Which models should I get?

Do not work it out yourself. Ask your computer:

```
python install.py --recommend
```

It looks at your graphics card, memory and free space, and says what suits you, how big it is, and how sure we are. Nothing is installed. If you like the answer:

```
python install.py --auto
```

The same advice is in the studio itself, under **This computer** at the top of the page.

## The short version

Look up your card's memory **and** your computer's memory (RAM). RAM is what most people run out of first.

| Graphics card | RAM | Filming | Pictures | Music | How sure |
|---|---|---|---|---|---|
| None, or an older one | any | bring your own clips | bring your own | bring your own | we tested editing |
| NVIDIA 6 GB | 32 GB | LTX-2.5 small, 1280 x 704 | FLUX.2 klein | ACE-Step | nobody has shown it |
| NVIDIA 8 GB | 32 GB | LTX-2.5 INT8, 1280 x 704 | FLUX.2 klein | ACE-Step | filming reported, rest by size |
| NVIDIA 12 GB | 32 GB, better 48 | LTX-2.5 INT8, 1280 x 704 | FLUX.2 klein | ACE-Step | reported |
| **NVIDIA 16 GB** | **32 GB** | **LTX-2.5 INT8, full HD** | **Qwen-Image-Edit Q4** | **ACE-Step** | **our own computer** |
| NVIDIA 24 GB | 64 GB | LTX-2.5 INT8, full HD | Qwen-Image-Edit INT8 | ACE-Step | reported |
| NVIDIA 32 GB and more | 64 GB | LTX-2.5 INT8, full HD | Qwen-Image-Edit INT8 | ACE-Step | reported |
| Any card | under 24 GB | not recommended | klein from 16 GB of RAM | ACE-Step | |
| Mac, AMD | | not set up by our installer yet | | | see below |

Downloads: filming 40 GB (small version 26), pictures 23 GB (INT8 31, klein 12), music 10 GB, the engine about 10 GB.

## How fast?

A five-second shot. Only what somebody measured. Settings differ, so read it as a rough idea.

| Card | Time | Size | Source |
|---|---|---|---|
| RTX 5090, 32 GB | 23 to 40 s | 1280 x 704 | [test, December 2026](https://dev.to/furkangozukara/ltx-25-in-comfyui-setup-vram-speed-audio-and-low-vram-runs-40ee) |
| RTX 3080 Laptop, 16 GB | 5 to 7 min | 1088 x 1920 | ours |
| RTX 4070, 12 GB | 7 min, 45 GB of RAM in use | | [test, August 2026](https://note.com/sepiablue/n/n85331fa19947?hl=en) |
| RTX 3060, 12 GB | 3 min | 720p | [report, November 2026](https://huggingface.co/Lightricks/LTX-2.5/discussions/106) |
| RTX 4060, 8 GB | 4 min for six seconds | 1280 x 704 | [test, August 2026](https://note.com/techno_aichannel/n/n7807617eb999?hl=en) |
| RTX 2080 Super, 8 GB | 9 to 10 min, 32 GB of RAM in use | 1280 x 704 | [test, December 2026](https://hamutetublog.com/en/ltx-2-5-comfyui-8gb-vram-video-with-audio/) |

## Why these models?

Chosen in December 2026 for four things together: they run at home, people speak in them, you may use the result in paid work, and you can download them without an account.

**Better ones we left out, and why**

- **MiniMax H3** makes better film than LTX-2.5 in [blind votes](https://artificialanalysis.ai/video/leaderboard/image-to-video/open-weights). Its [licence](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) does not allow using it, or showing its videos, in the United States, the European Union, the United Kingdom or South Korea without an agreement.
- **Kandinsky 6 Pro** won five of ten rounds in [one person's test](https://stuubzzz.studio/blog/ltx-2-5-vs-minimax-h3-vs-kandinsky-6-comfyui/), LTX-2.5 three. It takes several times longer, is said to need about 58 GB of RAM on a 16 GB card, and films at 864 x 480 before enlarging. With 64 GB of RAM it is worth a try for a shot that has to be right.
- **Qwen-Image 2.1** draws better than the version we use, but its licence forbids commercial use.
- **FLUX 3 Klein** allows commercial pictures if you earn less than 5 million US dollars a year. You must sign in and accept its terms, so an installer cannot fetch it for you.

## More quality from what you have

In the order we would try it:

1. **A better opening picture.** The film keeps its sharpness and its light. See [guide/pictures.md](guide/pictures.md).
2. **Another try.** Two or three takes of an important shot beat any setting.
3. **RAM.** From 32 to 64 GB does more for a small card than people expect.

**What did not help: the full decoder.** LTX-2.5 comes with two decoders, and the full one is described as sharper. We filmed one shot once and finished it both ways (full HD, five seconds, a talking man, 16 GB card). Side by side the faces, hair, hands and cloth look the same; the light one even kept a little more texture. So the studio uses the light one. That was one shot: if you want to try it on yours, put `ltx-2.5-video-vae-bf16.safetensors` in the `vae` folder and take the light file out.

## Choosing yourself

```
python install.py --choose film=q4 pictures=klein
```

Film: `int8`, `q8`, `q4`, `small`. Pictures: `qwen-int8`, `qwen-q4`, `klein`. The choice is written in `config.json` under `use`, and `film_frame` there is `full` or `hd`. INT8 files let the engine use your RAM more cleverly than the GGUF files (`q8`, `q4`), so try `int8` first. On our own laptop (16 GB card, 32 GB of RAM) we filmed the same two shots twice with both: INT8 took 233, 453, 338 and 413 seconds, Q8 437, 548, 588 and 352, and we saw no difference in the picture.

## No strong card, or no patience

You can also film on a card you rent by the hour, with the same models as in this table, or with paid models such as Gemini Omni, Kling, Seedance and Veo through your own fal.ai account. Both are under **This computer** on the page. Prices and steps: [guide/paid.md](guide/paid.md).

## Mac and AMD

Some people have run LTX-2.5 on a Mac with 64 GB and on AMD cards with 16 GB, and others got black videos or crashes. We could not test either, so the installer only sets up the editing part. If your own ComfyUI already films, connect it: `python install.py --use-engine /path/to/ComfyUI`.

## Tell us

You ran it on a computer that is not in the table? Card, RAM, version, size, seconds and minutes in an issue is all we need. That is how "nobody has shown it" becomes "reported".
