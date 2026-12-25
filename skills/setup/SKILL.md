---
name: setup
description: Installs or repairs Local Video Maker on this computer, the program the other reel skills need. Use when the person asks to install or set up Local Video Maker, when no studio is found, or when the engine or a model is missing.
---

# Set up Local Video Maker

The program comes with this plugin, in `${CLAUDE_PLUGIN_ROOT}`. It is copied to a folder of the person's own, so updates of the plugin never touch their films.

1. **Look first.** If `~/.local-video-maker.json` exists, its `home` is the installed studio. Run `python "<home>/install.py" --check` and repair only what is missing.
2. **Ask the computer.** `python "${CLAUDE_PLUGIN_ROOT}/install.py" --recommend` looks at the card, the memory and the free space, and says which models suit it, their size, and how sure we are. Do not choose from memory; models and advice change. Also check `python --version` (3.10 or newer) and `git --version`.
3. **Tell the person in plain words and ask once.** What they will be able to do, the download size, which drive (suggest the one with the most room), and how sure it is: "we use this ourselves", "others report it", or "nobody has shown it yet". Do not promise more than that. If they ask why this model and not another, or have a Mac or an AMD card, the answers are in `${CLAUDE_PLUGIN_ROOT}/MODELS.md`. No strong card: the studio can also film on a rented card or with paid models through their own fal.ai key; say that both cost money, and see `${CLAUDE_PLUGIN_ROOT}/guide/paid.md`. The film model has its own licence: free also for business under 10 million US dollars of yearly revenue (`THIRD_PARTY.md`).
4. **Install after their yes.** One command. It can take hours on slow internet, so run it in the background. If it stops, the same command carries on where it was.

   ```
   python "${CLAUDE_PLUGIN_ROOT}/install.py" --to "<folder>" --auto
   ```
   Only the studio, no filming: leave out `--auto`. They already have ComfyUI: add `--use-engine "<its folder>"`. Big files on another drive: `--models-dir "<folder>"`. A version they picked themselves: `--choose film=q4`.
5. **Prove it.** Run `.\reel.cmd open` (Windows) or `./reel.sh open` in the studio folder. With the engine: make a small reel with one picture and one three-second shot, look at both, and tell the person how long each took. That is the number to plan with. If it fails or crawls, take the next smaller version (`--choose film=q4`, then `small`) and set `film_frame` to `hd` in `config.json`.
