# The edit

`reel firstcut NAME` finds where each voice really starts and ends, trims to that, and writes captions in your spelling. That is a correct edit. Now make it a good one.

## Rhythm

- Begin a clip a fifth of a second before the voice. Leave a quarter of a second after it. In a fast argument, leave even earlier.
- The breath after the biggest line is part of the joke. Give it room, once.
- Footage the person brought in: the first cut has already left the silences out and zoomed every second clip a little, so the jumps look meant. Then cut what does not earn its place: false starts, repeats, "so basically".
- No fades between shots. A clean cut feels faster and hides more.
- A slow push in (`"zoom": [1, 1.08]`) keeps a still shot alive. Use it on a third of the shots, not on all.
- A cut that jumps between two pictures of the same size looks like a mistake. Zoom one of them in (`[1.2, 1.2]`), or put a detail between them.
- Same face in two shots running: change the size.

## Captions

- Every spoken word, correctly spelled, on screen exactly while it is said. Most people watch without sound.
- One to four words at a time, up to about 24 letters. Never one lonely word left over.
- Never show a punchline before it is spoken.
- Never over a mouth, never over the thing the joke is about. The studio keeps them under the chin; it does not know which object is the joke, so look, and set `caption_y` yourself.
- CAPITALS only for a shout.
- A caption is `[text, from, to]`, and may end with the second each word starts. The first cut writes those. If you change the words, leave that list out.
- `edit.caption` sets the style for the whole film: `{"style": "light", "accent": "#ffd84d", "size": 80}`. `plain` for drama and dry jokes; `light` (the spoken word changes colour) or `box` (it sits on a colour) for talk and advice; `one` (one big word at a time) only for fast talk. Never mix two styles in one film.

## Labels

A small white label (`label`) tells in one second what a line of talk would need five for: "LAST CHRISTMAS", "THE LANDLORD", "9 MONTHS LATER". At most three in a reel.

## Sound

- **Voices first.** The studio brings them to one level. Nothing else may play over the first word of the first line.
- **Music** about 28 below full scale (`-28`), lower under talk; the studio also lowers it whenever someone speaks. Music that tells people to laugh kills the joke. Stop it dead for the punchline: silence is the strongest sound you have.
- Made music often begins with one to three seconds of almost nothing. Use `skip`.
- **Sounds** where something touches something: thud, click, ring, ding, bells, buzz. `whoosh`, `boom` and `riser` for a change of place or a reveal. One good one beats six.
- Noise the model added between words: `"quiet": [[1.8, 2.3]]`. A whole shot: `"mute": true`.
- A narrator, a letter being read, or a thing that talks: film a person saying it (`voice_only`), then lay the voice over another picture with `edit.voices`.
- `"voice"` turns a clean voice into a call or a room: `phone`, `tape`, `echo`, `hall`; or into somebody else: `deep`, `high`, `robot`. `clear` makes a thin recording fuller. `"clean": true` takes out a fan or a hiss.
- `reel beats NAME tune` gives the seconds of the beat. Put cuts there in a film without talk. Never cut a word to reach a beat.

## Colour

`look` is `warm`, `bright`, `cold`, `cinema`, `golden`, `punch`, `candy`, `film`, `faded`, `old`, `noir`, `night` or `none`; a `.cube` file the person brought in is `lut:its_name`. One for the whole reel, unless the change of place is the point: dark amber to plain daylight is itself a turn. Phones in the sun lose dark scenes, so lift them.

## The end

- The strongest last picture is the first one, changed.
- An end card only when there is something to find: 2.5 to 3 seconds, four short lines, one colour, the address as a button. For entertainment leave it out and end on the line. A hard end makes people watch again.

## The finished file

1080 x 1920, 24 pictures a second, loudness around -14 LUFS, peak below -1. `reel cut` does this. No watermark.

## Watching

`reel watch NAME` makes sheets with five stills a second. Open **every** sheet, read **every** word it heard, and go through it like someone who paid for it:

- The first second: would you stop?
- Each cut: is the clip gone before the fault, does the line begin at once?
- Each caption: spelling, place, and is it there while the mouth moves?
- Edges: heads and faces cut in half.
- Things the script promised: are they really in it, in the final file, not in a take?
- `wrong` in the report must be empty. `think_about` needs a look from you.

Then fresh eyes, as in AGENTS.md. Then tell the person honestly what you could not check: the music, the movement, and whether it is funny.

## Everything the edit can hold

All of this can be done on the page by hand, and written in `reel.json` by you. Seconds in `captions`, `in` and `out` are seconds of the filmed take. `[2, 0.5]` as a moment means half a second into clip 2, so it stays with its clip when others move.

- **A clip**: `{"shot": "3", "in": 0.4, "out": 3.1}`. More for it: `"speed"` 0.25 to 4, `"flip": true`, `"zoom": [1, 1.1]`, `"center": [0.5, 0.4]`, `"look"` with `"look_power"` 0 to 1, `"volume"`, `"mute": true`, `"fade_in"` and `"fade_out"` in seconds.
- **Light and colour** of one clip: `"warmth"`, `"tint"`, `"shadows"`, `"highlights"` from -1 to 1, `"corners"` 0 to 1 for darker corners, `"sharp"` 0 to 1.
- **Movement** in a clip: `"keys": [[0, 1, 0.5, 0.42, 0], [1.2, 1.6, 0.4, 0.3, 0]]`: seconds of the filmed take (as in `in` and `out`), how close, where it looks (across, down), how much it is turned in degrees. The studio moves softly between them. With keys, `zoom` is not used. `"turn": 4` alone just tilts it.
- **An effect**: `"effect"` is `shake`, `split`, `vhs`, `dream`, `old` or `blur`, `"effect_power"` 0 to 1. For the one second that deserves it, not for the film.
- **A wide video in a tall film**: `"fit": "whole"` shows all of it with a soft copy behind. Leave it out to fill the picture. `reel follow NAME` writes `keys` that keep whoever talks in the picture.
- **A copy of a shot**: `reel steady NAME shot` takes out the shaking of a hand, `reel back NAME shot` runs it backwards, `reel cutout NAME shot` takes out a green or blue background so it can lie on top. Each makes a new shot, `shot_steady` and so on. Use that name in the clip.
- **The way in** to a clip: `"enter"` is `dissolve`, `black`, `white`, `push`, `up`, `wipe`, `iris` or `zoom`, `"enter_long"` its seconds. Leave it out for a clean cut, which is right most of the time.
- **A still as a clip**: `{"picture": "house", "seconds": 3, "zoom": [1, 1.1]}`.
- **On top** (`edit.layers`): a title `{"text": "NINE MONTHS LATER", "from": [2, 0.3], "to": [2, 2], "x": 0.5, "y": 0.16, "size": 90, "color": "#ffffff", "back": "#121216"}`, a picture `{"picture": "logo", "w": 0.3, "x": 0.8, "y": 0.1, "from": 0, "to": "end"}`, or another shot over the voice of this one `{"shot": "5", "in": 1, "w": 1, "from": [2, 1], "to": [2, 2.5]}`. `w` is the width; 1 fills the picture. A title is for what nobody says. Keep it off faces and captions.
- **Letters** for titles and `edit.caption`: `"font"` is `clean`, `tall`, `comic`, `hand`, `elegant` or `typed`; `"edge"` is `shadow`, `outline`, `glow`, `plate` or `none`; `"upper": true`. A title comes in with `"move"`: `fade`, `pop`, `up` or `type`. Emoji are drawn in colour, and work as stickers.
- **Moving things on top**: `"keys": [[0, 0.5, 0.3, 0.4, 0, 1], [1, 0.8, 0.2, 0.3, 10, 1]]`: seconds from when it appears, x, y, size (width for pictures, 1 for the title's own size), turn, how solid. Also `"turn"`, `"opacity"`, `"round"` (1 is a circle), `"h"` with `"w"` for a window of any shape (split screen is `"w": 1, "h": 0.5, "x": 0.5, "y": 0.25`), and `"blend"`: `screen`, `multiply`, `overlay`, `lighten` or `darken`.
- **Hiding something**, a face or a number plate: `{"hide": "blur", "x": 0.5, "y": 0.3, "w": 0.2, "h": 0.1, "from": ..., "to": ...}`, or `squares`. With `keys` it follows. Check every still between `from` and `to`: hidden once is not hidden always.
- **Loudness that changes** in music: `"keys": [[0, 1], [2, 0.2]]`, seconds from its start and how loud.
- **Pictures a second**: `edit.fps` is 24, 30 or 60. The film model makes 24. Only for the person's own faster videos.
- **A recorded voice**: a file in `music` with `"voice": true`, placed with `{"use": "me", "voice": true, "from": 0, "to": [4, 0]}`. The music goes down under it.
- **The file** (`edit.export`): `{"size": 1080, "file": "best"}`, `720`, `1440` or `2160`, and `small`. 1440 and 2160 are made bigger, not sharper.
