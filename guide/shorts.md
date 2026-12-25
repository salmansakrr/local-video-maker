# Shorts from a long video

A podcast, a webinar, a talk or an interview goes in; several finished shorts come out. The person can do all of it on the page ("Shorts from a long video"). You can do it better, because you understand what is said.

```
reel shorts "C:/videos/talk.mp4"              listens to all of it, then prints every sentence with its number and second
reel shorts ID choose moments.json            your moments, instead of the ones the studio found
reel shorts ID make --caption light           makes them all, or name some: make 3fa2 9c01
```

`moments.json` is a list: `[{"from": 41, "to": 52, "title": "I signed it without reading", "why": "a mistake with a price"}]`. The numbers are the numbers of the sentences, both included.

## Choosing

The studio's own choice goes by wording, voice and pace. It finds questions, numbers and quick talk, but it does not know a joke from a phone number. So read the whole text yourself and choose again.

1. **It must stand alone.** A stranger who saw nothing before has to understand it. If the first sentence has "he", "that" or "as I said" in it and nobody knows who or what, begin earlier or leave it.
2. **The first sentence is the hook.** Not "So, yes, I think that". Begin on the claim, the trouble or the question, also when the answer began ten seconds before.
3. **One thing per short.** A story with its end, one opinion, one useful trick, one laugh.
4. **Stop on the best line.** The last sentence is the end, not the way out of it. Leave before "anyway".
5. **20 to 60 seconds** for most. A strong 15 beats a full 60.
6. **Fewer.** Three good ones from an hour are better than ten. Do not fill up.
7. **The title is what somebody would say to a friend**, in the words of the video. Never promise what is not said in it. Never cut a sentence so that it means something else: that is somebody's real voice.

## What the studio does to each one

It cuts out the silences, writes the captions word by word, and turns a wide video into a tall one by keeping the face of whoever is talking in the picture. Two people who sit close are shown together; with two who sit apart it cuts from one to the other. Where there is no face, it shows the whole picture with a soft copy of it behind.

It follows the mouth that moves. In long answers that was right every time on the interview we measured. When two people take turns of three seconds it shows the wrong one in about one moment of three, and a hand or a microphone over the mouth makes it harder. So look:

1. Run `reel watch NAME` on every short and look at every sheet. Is it the one who talks? Is the head cut?
2. Wrong person or wrong place: change the `keys` of that clip (see [edit.md](edit.md)), or write `"fit": "whole"` and remove `keys`.
3. Read the captions against the sound: names, numbers, product names.

`reel follow NAME` does the same for any wide video in a tall film, `reel follow NAME 2 5` only for those clips.

## Whose video is it

Only cut videos the person made or may use. Clips of other people's shows are taken down, and the accounts with them.
