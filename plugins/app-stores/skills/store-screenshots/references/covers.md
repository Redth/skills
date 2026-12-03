# Cover art for the Meta Horizon Store

Meta's store page needs cover art as well as screenshots: one design with the app's title, at five shapes, and an icon.
Its rules were read 2026-12-03 ([asset guidelines](https://developers.meta.com/vr/resources/asset-guidelines/),
[cover art](https://developers.meta.com/vr/resources/vrc-quest-asset-2/)); `rules/meta.json` has each with its source.

## Ask before anything is drawn

No cover art yet? **Ask which it'll be:**

1. **They'll supply it.** Give them the sizes: hero 3000×900, landscape 2560×1440, square 1440×1440, portrait 1008×1440,
   mini landscape 1080×360, icon 512×512, all PNG. Then `store-listings` checks the files.
2. **They want it designed.** Ask for the direction: the character, scene or emblem it's built on; the mood; colours and
   type; covers they like; any art they own (key art, a render from the game, a photo) that can be used.

Wait for the answer. `cover-art.json`'s `direction` holds it in their words, and `covers.py` draws nothing without it.

## The art

`art` is one picture that fills every shape (2560 px wide or more): the user's own, or an SVG or picture made to their
direction. Use nobody else's art, characters or logos. A screenshot with a title on it is a weak cover: its main subject
should read at thumbnail size.

## Draw it

```json
{
  "version": 1,
  "direction": "Warm and simple: a plate of food on deep green, our name big.",
  "art": "art/plate.svg",
  "focus": [0.5, 0.85],
  "title": { "en-US": "Sample Recipes" },
  "font": { "family": "Brand Sans", "src": "fonts/BrandSans.woff2", "weight": 800 },
  "ink": "#FFF6E0",
  "shade": { "color": "#0A241D", "strength": 0.4 }
}
```

```sh
python3 <skill>/scripts/covers.py --out design/covers/warm      # a direction to show; one folder each
python3 <skill>/scripts/covers.py --guides                      # with the safe area outlined, to look at
python3 <skill>/scripts/covers.py                               # the chosen one, into graphics/meta/<locale>/
```

- `focus` is the art's point that stays in view when it's cropped; `covers.<cover>` gives one shape its own `art`,
  `focus` or `place`. `logo` (transparent) replaces the typeset title.
- `title` is the store's exact name in each language. Nothing else is written on a cover: no tagline, badge, price or
  quote.
- The title stays within the middle 80% × 60% of every cover. That's read from Meta's 20% top and bottom and 10% sides for
  logos; compare with its own bleed templates before submitting.

Open every picture, full size and as a thumbnail. Show the user two or three directions, change one thing a round, and
put the files in `stores.meta.graphics` only once they've approved them.
