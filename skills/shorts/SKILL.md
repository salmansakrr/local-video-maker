---
name: shorts
description: Cuts finished short videos out of a long one - a podcast, webinar, interview, talk or stream becomes several tall shorts with captions, no silences, and the face of whoever talks in the picture. Use when the person has a long video and wants clips, shorts, reels or highlights from it.
---

# Shorts from a long video

1. Find the studio: `home` in `~/.local-video-maker.json`. Not there: use the `setup` skill. The small install is enough, no graphics card needed.
2. Read `guide/shorts.md` in that folder. It says how to choose, and choosing is your part of the work.
3. Run `.\reel.cmd shorts "<file>"` (Windows) or `./reel.sh shorts "<file>"`. It listens to the whole video, on a laptop about a third of its length, so say that first. It prints every sentence with a number.
4. Read all of it, write your moments into a file, and run `shorts ID choose FILE`, then `shorts ID make`.
5. `reel watch NAME` for every short, open every sheet, fix what is wrong, and only then hand them over with one sentence about each.
