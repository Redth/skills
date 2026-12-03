# Meta Horizon Store (Quest)

Meta's pages were read 2026-12-03; `rules/meta.json` has each limit with its source and date.

## Nothing is sent

Meta has no API that writes a store listing, so `push.py` doesn't take this store:

- Its [server API](https://developers.meta.com/vr/documentation/native/ps-s2s-basics/) covers in-app purchases,
  achievements and leaderboards.
- Its `metavr` command line uploads builds; by [Meta's own submission
  skill](https://github.com/meta-quest/agentic-tools/blob/main/skills/hz-store-submit/SKILL.md) it doesn't complete
  the store listing, answer policy questionnaires or submit the app for review.

So `listing.py build` writes `out/meta/<language>/` (the words as text files, every picture named for its field) and
`out/checklist.md` lists each dashboard field with its value or file, for the user to enter. `listing.py preview`
draws the page. Don't drive the dashboard, and
don't claim anything in it was changed.

## Words

| Field in the config | In the dashboard (App Metadata > Name) | Limit |
|---|---|---|
| `meta.name` (null: `app.name`) | Name | 40 characters |
| `meta.shortDescription` | Short description | 500 |
| `meta.longDescription` (null: the shared `description`) | Long description | 1,500; 500 or more recommended |
| `meta.keywords` | Search Keywords | three to five recommended |

Meta's submission skill gives other numbers (30, 150 and 4,000 characters, a 1024×1024 icon). The documentation pages
are followed; if the dashboard refuses something they allow, say so and propose a rules update.

## Pictures

`stores.meta.screen` names the screen whose shots the store shows: at least five, each different, 2560×1440, PNG, the
app itself with nothing added. `stores.meta.graphics`:

| Key | Pixels | |
|---|---|---|
| `heroCover` | 3000×900 | cover art: the title, in the same design at every shape |
| `coverLandscape` | 2560×1440 | cover art |
| `coverSquare` | 1440×1440 | cover art |
| `coverPortrait` | 1008×1440 | cover art |
| `miniLandscape` | 1080×360 | |
| `icon` | 512×512 | opaque, square corners |
| `logo` | up to 9000×1440 | optional, transparent background |
| `spatialIconForeground`, `spatialIconBackground` | 180×180 | optional |
| `trailerCover` | 2560×1440 | with a trailer |

A graphic is one path, or a path per locale (`{ "en-US": "…", "de-DE": "…" }`), since the title is part of the art.

**No cover art yet? Ask, don't invent.** Two ways to go, and it's the user's choice:

1. they supply it: give them the table above and [Meta's bleed
   templates](https://developers.meta.com/vr/resources/asset-guidelines/#safe-areas);
2. it's designed for them: ask for the direction first (the main character, scene or emblem; the mood; colours and
   type; examples they like; art they own that can be used), then show it before any of it goes in the config (the `store-screenshots` skill's
   `covers.py` draws one design at every size).

## Answers only the user has

Never guess these: ask, and leave them `null` until answered.

- **`comfort`**: `COMFORTABLE` (generally no camera movement or player motion), `MODERATE` (may have more of both) or
  `INTENSE` (usually first-person camera motion, acceleration or significant movement).
- **`ageGroup`**: `TEENS_AND_ADULTS` (13+), `MIXED_AGES` (10 to 12 as well; needs Meta's Get Age Category API) or
  `CHILDREN` (10 to 12; no Platform SDK features). It's a declaration to Meta.
- **`category`** (`GAMES` or `APPS`) and **`genres`** (one to three, the main one first): the ids are in
  `rules/meta.json`, made from Meta's names.

## Languages

Meta publishes no list of its listing languages, so any locale passes the check: confirm each one is offered under
Manage Languages in the dashboard.
