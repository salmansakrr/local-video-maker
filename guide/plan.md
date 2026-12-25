# reel.json, every field

One file per reel: `projects/<name>/reel.json`. Names of pictures, shots and music use letters, numbers and `_`. Times inside a clip are seconds **in the take**, not in the finished reel.

```
title, shape                 tall (1080x1920), wide, square
idea                         hook, story, feeling, point: for you and the person, not for the models
look                         put before the words of every shot
avoid                        things to leave out of every shot, plain nouns
picture_style                replaces the studio's own "real film" words for pictures. Set it for a cartoon, clay, or a painting

pictures.<id>
  words                      see guide/pictures.md
  from                       up to three other pictures; in the words they are image 1, image 2, image 3
  seed                       same number, same picture
  pick                       which try is used. Without it, the newest

shots.<id>
  picture, end_picture       the opening picture, and the last one if it must arrive there
  words, say, seconds        see guide/shots.md. 2 to 6 whole seconds
  avoid, seed, title         title is the name on the page
  take                       which try is used
  voice_only                 true: filmed only for its voice, the first cut leaves it out

pictures.<id>, shots.<id>, music.<id>
  with                       "here", or a paid model from the person's own list. Without it, what they chose. See guide/paid.md

music.<id>
  words                      "solo felt piano, tender, slow, sparse, no drums, no vocals"
  seconds, bpm, key, seed    key like "F minor"
  pick

edit.caption                 for all captions: size (80), color, y (0 to 1)
edit.clips[]                 in the order they play
  shot, take                 which shot, and a try other than the chosen one
  in, out                    seconds in the take
  captions                   [["The bus", 0.4, 0.9], ["was full.", 0.9, 1.6]]
  caption_y, caption_size    0 is the top, 1 the bottom
  label, label_y             the small white label
  zoom, center               [1, 1.08] pushes in slowly; center [0.5, 0.45] is where it looks
  shake                      [1.2] jolts the picture at 1.2 seconds
  look, look_power           see "Colour" in edit.md; power 0 to 1
  warmth, tint, shadows, highlights, corners      -1 to 1 (corners 0 to 1)
  effect, effect_power       shake, split, vhs, dream, old, blur
  voice, clean               clear, phone, tape, echo, hall, deep, high, robot; clean: true takes out fans and hiss
  volume, mute, quiet        quiet is a list of [from, to] to silence
  snow                       true

edit.clips[] as an end card
  card                       lines[], accent, small[], button, note, logo (file in the reel's folder), back, text, color
  seconds                    2.8

edit.layers[]                what lies on top: see "Everything the edit can hold" in edit.md
edit.voices[]                shot, in, out, at, voice, volume: a voice over another picture, taken from any shot
edit.sounds[]                play, at, volume
edit.music[]                 use, from, to, volume (-28), fade [in, out], skip (seconds left out at its start)
```

**Moments** (`at`, `from`, `to`) are a number of seconds, `"end"`, or `[clip, seconds]`: `[3, -0.15]` is just before the third clip starts. Use the clip form. It stays right when you trim something earlier.

**Sounds:** whoosh, thud, boom, click, bells, ding, ring, buzz, riser.
