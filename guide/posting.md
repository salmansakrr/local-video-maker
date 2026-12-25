# Words for posting, and the plan

The plan is the person's calendar: what goes out when, on which channel. You prepare posts. You never put anything online and never say you did: handing a video over is a button only the person has.

```
reel plan                   channels, their times, the next free time, and every post
reel plan put FILE.json     adds or changes one post
```

Write the file into the film's folder, for example `projects/<name>/words.json`:

```json
{"id": "only when you change one that exists", "reel": "<name>", "title": "Name in the calendar", "date": "next",
 "out": {"youtube": {"title": "...", "text": "..."}, "tiktok": {"text": "..."}, "instagram": {"text": "..."}, "facebook": {"use": false}}}
```

Only what you name changes. `"date": "next"` takes the channel's next free time. Leave the date out when you were only asked for words. A post that is already handed over cannot be changed; tell the person to take it back first.

## The words

1. **Watch the film first** (`reel watch <name>`), then write about what is really in it.
2. **The first line does the work.** It is all people see before "more". Say the situation or ask what the film makes people wonder. Do not retell the joke, do not give away the end.
3. **One question or one thing to do**, at the end, that takes a word to answer. "Him or the laptop?" beats "What do you think?".
4. **YouTube title:** under 60 letters if you can, 100 at most. What happens, in plain words. `#shorts` for a tall film under three minutes.
5. **Other words for each place.** TikTok short and spoken, Instagram a little warmer, Facebook a whole sentence for people who do not know the channel. Same facts everywhere.
6. **Three to five hashtags** that fit the film. What the channel puts under every caption is added by itself: see `under_every_caption`, and do not repeat it.
7. **True things only.** No invented numbers, prizes, offers or links. If a sale, a price or a link is needed, ask.
8. Leave "made with AI" to the switch in the plan. It is on, and the platforms ask for it.

Letters at most: YouTube 5000 under the title, TikTok 2200, Instagram 2200, Facebook 5000.

## What to post next

When the person asks, look at `views` in `reel plan`. Compare films that have been out equally long, say what the best ones have in common, and how few they are if they are few.
