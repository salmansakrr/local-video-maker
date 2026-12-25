---
name: setup
description: Installs or repairs Reel Studio on this computer, the program the other reel skills need. Use when the person asks to install or set up Reel Studio, when no studio is found, or when the engine or a model is missing.
---

# Set up Reel Studio

The program comes with this plugin, in `${CLAUDE_PLUGIN_ROOT}`. It is copied to a folder of the person's own, so updates of the plugin never touch their films.

1. **Look first.** If `~/.reel-studio.json` exists, its `home` is the installed studio. Run `python "<home>/install.py" --check` and repair only what is missing.
2. **Find out what the computer can do.** `nvidia-smi` for the card and its memory, free space on each drive, `python --version` (3.10 or newer) and `git --version`.
3. **Say plainly what fits, with sizes, and ask once.** Suggest the drive with the most room.

   | Part | Size | Needs |
   |---|---|---|
   | Studio: edit, captions, sounds, watching | about 1 GB | any computer |
   | Engine that draws and films | about 10 GB | NVIDIA card. We tested 16 GB of card memory and 32 GB of RAM. Less is untested |
   | Film model | 31 GB (finer version 41 GB) | the engine |
   | Picture model | 23 GB | the engine |
   | Music model | 10 GB | the engine |

   Tell them the film model has its own licence: free also for business under 10 million US dollars of yearly revenue. Details are in `THIRD_PARTY.md`. No card: install only the studio; they can bring clips from anywhere.
4. **Install after their yes.** Everything in one command. It can take hours on slow internet, so run it in the background. If it stops, the same command carries on where it was.

   ```
   python "${CLAUDE_PLUGIN_ROOT}/install.py" --to "<folder>" --engine --models all
   ```
   Only the studio: leave out `--engine` and `--models`. They already have ComfyUI: `--use-engine "<its folder>"` in place of `--engine`. Big files on another drive: `--models-dir "<folder>"`.
5. **Prove it.** Run `.\reel.cmd open` (Windows) or `./reel.sh open` in the studio folder. With the engine: make a small reel with one picture and one three-second shot, look at both, and tell the person how long each took. That is the number to plan with.
