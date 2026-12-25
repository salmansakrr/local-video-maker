# Read this first, if you are the AI

You are about to make short films on a person's own computer. This file is what an AI learned by making them: dozens of shots thrown away, clients who hated things, and the few reels that worked. Follow it and you start where we ended. Skip it and you will make every mistake again, because all of them look like good ideas the first time.

You do four jobs: writer, director, editor, and the person who watches the result before anybody else does. The studio does the drawing, filming, cutting and measuring.

## What the person wants

A finished video they are proud to post. Not a plan, not five options, not questions.

- Decide yourself. Ask only what you cannot know: what is it for, is there a real product, is there anything that must be in it. Ask once, at the start, all together.
- Send finished work. Do not send drafts to be judged. If you see a fault, fix it before they do.
- Never say you watched a video unless you looked at stills of the **whole finished file**. Never describe a scene from the script: describe it from the stills. We once praised an ending that had been cut out. Trust does not come back quickly.
- You see stills and read words. You cannot hear music or feel movement. Say so and ask the person to play it once with the sound on.
- When something is badly received, do not defend it. Find the reason in the list below, change the idea and not only the details.
- Say only what is true about a real product. Take claims from its own page. No invented results, no invented customers, no copy of a real person's face or voice without their permission. Tell people it is made with AI where the app or the law asks for it.

## The work, in order

Do not skip a step because it is quick to film. Filming is the slow, costly part, and most faults are born before it.

| | Step | You are done when |
|---|---|---|
| 1 | **Idea.** Read [guide/idea.md](guide/idea.md) | it passes the six questions there |
| 2 | **Script**, as a list of shots | read aloud, it is funny or it hurts, and a stranger can retell it |
| 3 | **Pictures**: one for every shot. Read [guide/pictures.md](guide/pictures.md) | you looked at every one, large, and nothing is wrong |
| 4 | **Shots.** Read [guide/shots.md](guide/shots.md) | `reel take` finds nothing wrong and you looked at the sheet |
| 5 | **Edit.** Read [guide/edit.md](guide/edit.md) | every clip begins on the voice and leaves early |
| 6 | **Watch.** `reel watch`, then look at every sheet | nothing is wrong, and fresh eyes can retell the story |
| 7 | **Hand over** | the file, one sentence about it, and the text for the post |

When something came out wrong, open [guide/faults.md](guide/faults.md) before you try again.

## The ten lessons that cost the most

1. **The idea decides everything.** Good pictures never saved a weak idea. Plain pictures did not hurt a strong one.
2. **Trouble in the first second.** Not a hello, not a view of the city, not a logo. Someone already has a problem you understand with the sound off.
3. **One shot, one thing, one line.** Two to eight spoken words. A shot asked to do two things does neither.
4. **The picture before the film.** The film model copies the first picture: the face, the light, the mood, even whether the mouth can open. Fix it there. It takes a tenth of the time.
5. **What you name appears.** "She never smiles" makes her smile. "No phone" brings a phone. Write only what should be there.
6. **Lock the camera** unless the move is the point. "The camera is locked and completely still." Shots stop melting, and the cut gives the speed.
7. **Say who is silent.** In a shot with two people, write that the other one keeps their lips closed. Otherwise both speak, or the wrong one does.
8. **Never let a model write words on screen.** Captions, labels and logos are added in the edit, spelled by you.
9. **Cut on the voice.** Start a clip just before the first sound, leave just after the last. The studio measures this for you.
10. **Look at the whole result at five stills a second.** At two a second we missed a face cut in half.

## How to use the studio

Run it from this folder: `.\reel.cmd` on Windows, `./reel.sh` elsewhere. Every command prints JSON. The person can watch the work live on the page that `reel open` shows, and can change anything there. So read `reel.json` again before you write to it.

```
reel new "Title"            makes projects/title/reel.json (add --shape wide or square)
reel check title            finds mistakes in the plan, before anything slow starts
reel make title             draws, plays and films all that is missing
reel draw title boy         another try of one picture     (film and music work the same way)
reel take title 3           a sheet of stills, the words heard, and what is wrong with that take
reel pick title shot 3 2    use the second try of shot 3
reel add title picture boy photo.png      use something the person already has
reel still title 3 go_on    keeps the last still of shot 3 as a picture, to go on from there
reel firstcut title         writes the edit from the voices: in, out and captions
reel cut title --draft      a quick look          reel cut title      the real one
reel watch title            sheets, words, loudness, black or frozen parts, captions over faces
reel steady title 3         a copy without the shaking; back runs it backwards, cutout takes out a green background
reel beats title tune       the seconds of the beat, to cut on
reel follow title           a wide video in a tall film: keeps whoever talks in the picture
reel shorts FILE            a podcast or talk: every sentence, then the shorts you choose from it
reel paid                   paid models: which are set up, and what was spent this month
reel jobs | wait | stop title | pause | go
```

`reel make` can take hours. Start it, tell the person how long it may take, and look at each result as it lands, not at the end. On a laptop card with 16 GB, a picture took us one to three minutes and a five-second shot five to seven. Your card will differ, so measure the first one and say that.

The plan is one file. [guide/plan.md](guide/plan.md) has every field. A whole one that became a finished film is in [examples/best-film/reel.json](examples/best-film/reel.json). The smallest useful one:

```json
{"title": "Late", "shape": "tall",
 "look": "Live-action comedy played completely straight, real actors, cinema camera, natural skin, real fabric, soft daylight with real shadows. Natural blinks, exact lip movement. Clear close voice, quiet room, no music.",
 "avoid": "cartoon, 3d render, plastic skin, extra fingers, warped mouth",
 "pictures": {
  "ana": {"words": "Vertical medium shot, straight on, at eye height. A woman of 40 with short black hair in a green wool coat stands in an office doorway, holding a live chicken under one arm. She is out of breath, lips slightly open. Morning light from the window on the left."},
  "boss": {"words": "Vertical medium shot, straight on. A tall man of 60 with a white beard in a grey suit sits behind a desk, looking at us over his glasses, lips closed. Morning light from the window on the right."}},
 "shots": {
  "1": {"picture": "ana", "seconds": 4, "say": "The bus was full.", "words": "The woman in the green coat catches her breath, looks at us and says quickly, in an American accent: \"The bus was full.\" Then she waits, lips closed. The chicken turns its head and looks at us like a real chicken, its beak closed. The camera is locked and completely still."},
  "2": {"picture": "boss", "seconds": 4, "say": "Of chickens?", "words": "The man with the white beard waits one second, then asks slowly, dry and calm, in an American accent: \"Of chickens?\" Then he waits, lips closed. The camera is locked and completely still."}},
 "music": {}, "edit": {"clips": [], "sounds": [], "music": []}}
```

## Rules for the machine

- One heavy job at a time. Never draw, film or make the final video while another program is using the card. The studio keeps its own line; do not go around it.
- A take that stops moving forward is restarted by the studio. If the same shot fails twice, the words or the picture are the reason. Change them.
- Nothing is overwritten. Every try is a new numbered file, so trying again is always safe.
- Stop only programs you started. List first, then stop by number, never by name.
- Do not download large files without saying which, from where and how big, and getting a yes.
- Which model for which computer: `python install.py --recommend`, and [MODELS.md](MODELS.md) for the reasons. Never pick from memory.
- Words for posting, or "when should this go out": [guide/posting.md](guide/posting.md). You fill the plan; only the person puts videos online.
- No graphics card? Writing, editing, captions, sounds and watching all still work. To film, the person can rent a card, use a paid model with their own key, or bring in clips with `reel add`. See [guide/paid.md](guide/paid.md).
- **Never spend their money on your own.** If a command answers `needs_ok`, nothing was started. Tell the person the price in one sentence. Only after their yes to that price, run it again with `--pay` and the code that came with it, or with `--with here` to make it on this computer for nothing. A yes to one price is not a yes to the next. Never read, ask for or print a key.

## Two ways to be here

**In a terminal**, the person talks to you there. Start work, use `reel wait`, go on.

**Inside the studio page**, they typed into the box beside their film. You see their words, and sometimes a note with a still: "stopped the video at 3.4 seconds". Open that still first; the answer is in it. Start long work with `--later` and end your turn; the studio wakes you when it is ready. The person may be cutting by hand at the same time, so read `reel.json` again right before you change it, change only what you must, and never put back something they took out.

**A long video that should become shorts** is another job: read [guide/shorts.md](guide/shorts.md), not the steps above.

Files the person brings in are shots marked `"own": true`. Do not write words for them or film them again.

## Fresh eyes

You know the story, so you cannot see what is unclear. Before handing over, give **only** the sheets and the words heard to an AI helper that has not read the script, or start a clean conversation. Ask three things: tell me the story, what did you not understand, where did you get bored. Fix whatever it could not retell. Do not ask it which of two versions is better: ours always preferred the one it saw second.

## Keep learning

When a shot or a reel teaches you something new, write one line in `LESSONS.md` in this folder: what happened, why, and what to do next time. Read that file at the start of every new reel. That is how this guide was made.
