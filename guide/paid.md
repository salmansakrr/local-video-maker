# Paid models and rented cards

Everything in this studio works on the person's own computer for nothing. These two are for people without a strong card, for people in a hurry, and for the one shot that has to be perfect. **They cost real money. Nothing is started before the person has seen a price and said yes.**

## Which one

| | Good for | Costs | What leaves the computer |
|---|---|---|---|
| This computer | everything, if the card is strong enough | electricity | nothing |
| A rented card | many shots, the same models and lessons as here | by the hour, also when it does nothing | words and pictures of each shot |
| A paid model | a few shots, no card at all, the hardest shot of a film | by the second of film | words and pictures of that shot |

Roughly, on prices of 25 December 2026: a film of ten shots of four seconds costs about 5 dollars with Gemini Omni Flash 1.2 in full HD and about 50 with Seedance 2.6. An RTX 4090 at RunPod costs 0.89 dollars an hour. Prices move, so go by what the page shows on the day.

## Paid models, at fal.ai

1. The person makes a key at [fal.ai](https://fal.ai/dashboard/keys) and puts it in on the page, under **This computer**. Never ask them to give the key to you, and never look for it.
2. There they choose who films, who draws and who plays music, and a limit for the month. The limit starts at 10 dollars.
3. Any other model fal has can be added by name. The studio reads which settings it takes.

A single shot or picture can choose for itself in the plan: `"with": "here"` or `"with": "kling/v4.5-preview/image-to-video"`. Only models in the person's own list count; everything else in `with` is ignored.

What is good to know:

- **The price is fal's own**, asked for exactly that request. If fal gives none, the studio's own list is used; if that has none either, nothing is sent.
- The studio writes down what it was told. The bill from fal is the truth.
- **A bad take is paid for too.** So do the cheap thing first: get the opening picture right here, check the words against [shots.md](shots.md), film one shot, look at it, then the rest.
- Lengths differ. Some models only film 4, 6 or 8 seconds. The studio takes the next longer one and the edit cuts the rest.
- Stopping asks fal to stop, but a shot that has begun may still be charged.
- After a restart the studio fetches what was already ordered. It never orders the same one twice by itself.
- Most of them speak and make sound, like the model here. Not every one takes a last picture; the studio says so before anything is sent.

## A rented card

It runs the same models as this computer, in the larger versions, and the studio stays here. The page has the steps under **This computer**. In short: start a ComfyUI machine at a provider, paste one command into its terminal, put its address and password into the page, press Connect.

- 24 GB of card memory or more, and a volume of at least 111 GB for everything (the models are 81 GB).
- The same command is printed by `reel rent`. It can be run again safely: finished files stay, broken downloads go on.
- **The machine costs money until it is stopped at the provider**, also while nobody films. Say this to the person when the last shot is done.
- An address with a password must begin with `https://`, unless the machine is in the same home.
- We tried the command and the connection with a pretend machine on our own computer, and not yet on one we rented. If something is different at your provider, tell us.

A second computer at home with a strong card works the same way: its ComfyUI has to be started with `--listen`, and only in a network you trust.
