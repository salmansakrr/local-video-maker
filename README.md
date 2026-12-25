# Local Video Maker

**Your AI writes it, films it, cuts it and watches it back. On your own computer.**

Local Video Maker gives Claude, or any AI that can run commands, everything it needs to turn one sentence into a finished short video: pictures of the cast, talking shots with moving lips, captions, sounds, music and the final cut. No monthly credits, no watermark, and nothing leaves your computer unless you ask for it. A posting plan for all your channels is in it too. And if you want a paid model or a rented graphics card for a shot, both are built in: you see the price first.

It also comes with the part that took us longest: [AGENTS.md](AGENTS.md) and the [guide](guide/), the lessons from every reel that failed before the good ones. Your AI reads them first.

https://github.com/user-attachments/assets/5790c49b-7b55-4929-8eeb-addac3d72284

![Best Film, six stills](docs/best-film.jpg)

**"Best Film", 34 seconds** (also [as a file](docs/best-film.mp4)). Written with Claude; every face, voice and note was made with this studio on one gaming laptop. The whole plan is in [examples/best-film](examples/best-film/reel.json): copy the folder into `projects` to film your own version.

![The editor, with Best Film open](docs/edit.png)

## Start with Claude Code

```
claude plugin marketplace add salmansakrr/local-video-maker
claude plugin install local-video-maker@local-video-maker
```

Then open Claude Code and say:

> set up Local Video Maker

It looks at your computer, tells you what fits and how big it is, and installs it after your yes. After that:

> make me a reel about a man who finds out his plant has been texting his mother

Or type it on the page itself: `reel open` asks one question, "What should your film be about?", and your own Claude does the rest beside the film while you watch.

**Only want to edit your own videos?** Drop them on the page. It cuts the silences, writes the captions and lets you cut the film by its words. That part needs no graphics card and no AI account.

**Have a podcast, a webinar or a long talk?** Choose "Shorts from a long video". It listens to all of it, finds the moments worth cutting out, and makes them into finished tall shorts: silences out, captions in, the face of whoever is talking in the picture. As many as you like, no watermark, no graphics card, no account.

## Start by hand, or with another AI

You need [Python 3.10 or newer](https://www.python.org/downloads/) and, for filming, [Git](https://git-scm.com/downloads).

```
git clone https://github.com/salmansakrr/local-video-maker.git
cd local-video-maker
python install.py --recommend
python install.py --auto
```

Then double-click `reel.cmd` on Windows, or run `./reel.sh open`. Point your AI at this folder. Most look for `AGENTS.md` by themselves; if yours does not, tell it to read that file first.

## What it needs

| You want to | You need |
|---|---|
| Edit, caption, add sound, check videos | any recent computer, about 1 GB |
| Draw pictures and film shots as well | an NVIDIA card with 8 GB or more, 32 GB of RAM, and 50 to 90 GB of disk |

**Not sure what to get?** Open "This computer" on the page, or run `python install.py --recommend`. Both look at your computer and tell you which models suit it; the page downloads them and shows how far it is. The whole table is in [MODELS.md](MODELS.md).

We built and tested it on Windows with 16 GB of card memory and 32 GB of RAM. There a picture took one to three minutes and a five-second full-HD shot four to eight. On smaller cards we go by what other people measured. On Linux and Mac our automatic tests pass, but nobody has filmed there yet, and AMD cards are untested. If you try one, tell us what happened.

No such card? You still have three ways to film:

| | |
|---|---|
| **Rent a card** | Start a ComfyUI machine at RunPod, Vast.ai or anywhere else, paste one command into it, and put its address into the page. Same models, your films stay here |
| **Use a paid model** | Put in your own key from fal.ai and choose Gemini Omni, Kling, Seedance, Veo, HappyWan, MiniMax or any other model they have. For the whole film or for one shot. The price comes first, with a limit for the month |
| **Bring clips in** | Anything filmed or made anywhere else |

Both cost money, which you pay to them and not to us. How it works and what it costs: [guide/paid.md](guide/paid.md).

## What is inside

- **One plan per film.** `reel.json` holds the story, pictures, shots and edit. You and your AI change the same file.
- **Same face in every shot.** Pictures are drawn from a master picture of each person.
- **A first cut in seconds.** It listens to every shot, trims the silence and writes captions in your spelling, at the moment each word is said.
- **Shorts from a long video.** Every sentence is written down, every moment can be moved by a sentence, and Claude can choose them if you like. See [guide/shorts.md](guide/shorts.md).
- **Point at a mistake.** Stop the video anywhere, press "Something is wrong here", say it in your own words. Claude gets that exact picture and fixes that exact moment.
- **Your voice.** Record it on the page while the film plays. The music goes down by itself while you talk.
- **Cut by words.** Everything said is on the page. Mark the words you do not want and press Delete: picture and voice go with them.
- **Your own videos too.** Any size, any phone, 24, 30 or 60 pictures a second.
- **It watches the result.** Five stills a second, every word heard, loudness, black or frozen parts, captions over faces.
- **Do it by hand if you like.** Write your own pictures, shots and tunes on the page. Claude is there when you want it.
- **It does not give up.** Work waits in line, a stuck shot is restarted, and it goes on after a restart of the computer.

## The editor

You can cut a whole video here without ever asking an AI. Everything plays at once, before anything is rendered.

| | |
|---|---|
| **Cutting** | split, trim, slip, copy, choose many, swap a clip and keep its timing, snap, marks, undo, earlier versions |
| **Quick tools** | cut out the silence, jump cuts, cut to the beat, freeze a picture, a slow moment, 0.25 to 4 times speed, backwards |
| **Picture** | zoom and turn with keys, follow the face of whoever talks, steady a shaky shot, split screen, picture in picture, circle, green screen, cover a face or a number plate |
| **Colour** | twelve filters, light, contrast, warmth, tint, shadows, highlights, darker corners, sharpness, your own `.cube` LUTs |
| **Effects and crossings** | shake, colour split, tape, dream, old film, blur; dissolve, push, wipe, circle, zoom and more |
| **Captions** | written from the voice, word by word, ready-made looks, six kinds of letters, any colour, colour emoji, Latin, Greek, Cyrillic, Arabic and Hebrew; `.srt` in and out |
| **Titles and stickers** | anything can move, grow, turn and fade with keys |
| **Sound** | record your voice, take out noise, room and phone effects, loudness that changes, music that goes down under talk, sounds |
| **Out** | up to 4K, 24, 30 or 60, tall, square or wide, GIF, MP3, WAV, subtitles, cover picture. No watermark |

You can also open the studio on your phone at home, with a code. That is off until you switch it on.

### The posting plan

A calendar for all your channels, with a month, a week, a board and your results. Every channel has its own posting times; drop a video on a free one, or let the plan fill them. Each place gets its own title and words, which Claude can write after watching the film.

- **By hand, free:** the studio reminds you ten minutes before, when it is time, and again until it is out. Missed one? One button moves the whole plan along. The video and the words are ready to take along, on your phone too, and the whole plan goes into your calendar app.
- **By itself:** hand a video over ahead of time and it goes online on YouTube, TikTok, Instagram and Facebook at its hour, even when your computer is off. This runs through [upload-post.com](https://www.upload-post.com), a company of its own, with your account and key. Their free plan had 10 uploads a month without TikTok when we looked on 25 December 2026. You see every word and every account before you say yes, and you can take it back until it goes out. Claude cannot press that button.

## What it cannot do

Paid models and rented cards were tested against a pretend fal and a pretend machine, and the prices and settings against the real fal. We have not yet paid for a real one; tell us how yours went. Posting by itself was tested against a pretend service, not yet with a real account. It does not open Premiere and CapCut projects. When it follows a face, it goes by the moving mouth: right all the time in long answers on the interview we measured, but in about one moment of three the wrong person when two people take turns of three seconds. Without Claude it chooses moments by wording and voice, so it can miss the funniest one. It does not count your views by itself. It cannot judge a joke or hear whether the music fits. Voices and faces are good, not perfect, and some shots need three tries. Shots are two to six seconds long. You still need an idea worth watching, and that is what the guide is for.

## Fair use

Do not copy a real person's face or voice without their permission. Do not present invented people as real customers. Say it is made with AI where your app or your law asks for it.

## Licence

Our code and guide: [MIT](LICENSE). The models and tools it downloads have their own terms, listed in [THIRD_PARTY.md](THIRD_PARTY.md). The film model is free also for business under 10 million US dollars of yearly revenue.
