# Shots: writing for the film model

The model makes picture, voice and lips together, two to six seconds at a time. It sees the opening picture, so do not describe that again. Write what **happens**.

## The sentence that works

> *Who, by something you can see* + *one small action* + *how they say it* + *the line in quotes* + *what they do after* + *what the others do* + *the camera*.

> The woman in the green coat catches her breath, looks at us and says quickly, in an American accent: "The bus was full." Then she waits, lips closed. The chicken beside her turns its head and looks at us like a real chicken, its beak closed. The camera is locked and completely still.

Every part is there for a reason we paid for:

- **Who:** by clothes or hair, never by a name. The model does not know names.
- **One action** before or after the line, not during it.
- **How:** two or three words for the voice, and the accent, the same in every shot of that person. "in a warm, slightly hoarse, proud voice, in an American accent".
- **The line** exactly as it should be said. The same words go in `say`.
- **After:** "Then she waits, lips closed." Without it she goes on talking nonsense, or the end has no room to cut.
- **The others:** "The man behind her only smiles, lips closed, and never speaks."
- **The camera** still, unless the move is the point of the shot.

## Things that go wrong in the voice

- Words in CAPITALS are spelled letter by letter. Write normally here, use capitals only in the captions.
- Directions that sound like speech get spoken. "like telling a friend a secret: quiet and quick" can come out of her mouth. Describe manner in short words, away from the quotes.
- A shout as the first sound is cut off. Give one quiet second first: "waits one second, then shouts".
- Two lines in one shot need a real pause between them: "She waits a moment. Then she says softly: ...".
- A voice on a phone or a recording: film it clean, make it a phone voice in the edit.
- Phones: the model puts every "phone" to an ear. For reading a screen call it "a small dark card in her hand".

## Things that go wrong in the picture

- **Feelings:** big words give overacting. Write one or two signs: "her chin trembles once, she swallows".
- **"Never", "no", "without":** what you name appears. Say what is there instead. Things to leave out go in `avoid`, as plain nouns.
- **Hands:** a hand that points lets go of what it held. "keeps holding the cup with the other hand the whole time".
- **Animals:** "like a real horse, its mouth closed", or it talks.
- **Still people:** "the people behind them stand like statues", or the whole room starts dancing.
- **Movement:** real steps, not a word. Not "dances" but "steps left, claps, turns once".
- **Two events:** "the door closes and the light goes out" gives neither. Two shots.
- **Nobody speaks:** write "Nobody speaks, their lips stay closed", and mute that shot in the edit; the model likes to add noise.

## Length

`words ÷ 2.5 + 1` seconds, rounded up. A longer shot takes longer to film and drifts more. Reactions need two or three seconds.

## Going on from the last shot

Same place, same moment: `reel still NAME 3 go_on` keeps the last still of shot 3 as picture `go_on`. Use it as the opening picture of the next shot. To arrive somewhere exact, give an `end_picture` too.

## The order to film in

The hardest shot first: the one the reel dies without. If it cannot be made, you want to know before you film the other twelve. Then the opening. Then the rest.

## Looking at a take

`reel take NAME shot` listens and looks for you. Then look at the sheet yourself:

1. Was the line said, all of it, by the right mouth?
2. Is it the same person from first to last still?
3. Did anything melt, double, vanish or pass through something?
4. Does the moment work: the look, the pause, the turn of the head?
5. Is there a good two seconds in it? A take with a bad end is still a good take. Cut before the fault.

Good: keep it and move on. Nearly: film once more, same words. Wrong twice the same way: change the words or the picture.

## What somebody reads

A message on a phone screen, a letter, a sign: the film model cannot write it, and a blank card tells nobody anything. Film the face that reads it, and put the words over it as a title in the edit (`layers`, see [edit.md](edit.md)). If the joke is in the message, the message must be readable.
