---
name: store-signing
description: >
  Use this skill to upload a Quest build to Meta's alpha, beta or release candidate channel for our testers, check
  whether an APK is ready for the Meta Horizon Store (signing, manifest, SDK levels, size), move a Quest build from
  one release channel to another, see what an upload would do before it's sent, set up Quest uploads in CI, or explain
  why Meta turned a build down. Any stack that makes an APK (Unity, Unreal, native, Godot). Do not use for releasing a
  Quest app to the public, TestFlight, Google Play, Amazon, Steam or itch.io uploads, iOS or Mac signing and notarizing
  (to follow), building the app, or the store listing's words and pictures (store-listings).
license: MIT
---

# store-signing

Gets a signed build to a store's testers: checked on this machine, planned, then uploaded exactly as planned. This
version does **Meta Quest**. The other stores, Apple signing and notarizing are to follow (issue #14).

## Purpose

- **Check** an APK against what Meta asks of a build, offline: `rules/quest-build.json`, each rule with its source and date.
- **Plan** an upload, or moving a build to another channel: the dry run. Nothing is contacted.
- **Apply** exactly that plan, through Meta's own command-line tool.

## Non-goals

- **Releasing to the public.** The production channel is always refused, whatever it's called (`store`, `LIVE`…): on a
  published app a build there goes out to everyone at once. That's done in Meta's dashboard, by a person.
- Building or signing the app: its own build system does that. This says what's wrong with the result.
- Driving Meta's dashboard. Inviting testers by email is a step for the user.

## Inputs

| Input | Where |
|---|---|
| The APK | the build's output: a release build, signed with the app's own key |
| The app's id | `--app-id`, `META_APP_ID`, or `app.ids.meta.appId` in `store-listing.json` |
| The age group | `--age-group`, `META_AGE_GROUP`, or `stores.meta.ageGroup` there. A declaration to Meta: **ask, never guess** |
| A credential | `META_APP_SECRET` (the dashboard's API page) or `META_USER_TOKEN`, from the environment only |
| Meta's tool | `ovr-platform-util` on `PATH`, or `OVR_PLATFORM_UTIL` ([references/quest.md](references/quest.md#metas-tool)). Only `apply` needs it |

Prerequisites: Python 3.8+ (stdlib only), on macOS or Linux.

## Workflow

1. **Check:** `quest.py check app.apk`. With an earlier upload, add `--last-version-code` and `--cert` (its certificate's
   SHA-256): updates must count up and keep the key. Errors are fixed in the build, not here.
2. **Plan:** `quest.py plan app.apk --channel alpha --notes "…"`. Show the user what it printed: the app, build, channel,
   notes and age group. **Stop there.**
3. **Apply only when the user says so:** `quest.py apply plan-quest.json`. Report what Meta's tool said, as it came.
4. **Testers:** say how they're invited ([references/quest.md](references/quest.md#testers)); don't claim it was done.

To move a tested build on: `quest.py move --from beta --to rc`, then the same: show it, wait, apply.

## Agent rules

1. The user sends. A plan isn't permission, and permission for one upload isn't permission for the next.
2. Never upload to production, or work around its refusal with Meta's tool directly.
3. Never guess the age group or the app's id.
4. `--accept <rule>` is the user's choice, after they've heard what the rule is for.
5. Secrets stay in environment variables: never in a file, a commit, a command you print or the chat.
6. A failed upload may still have arrived: look in the dashboard before trying again.

## Validation

- `check` exits 0, or each error was accepted by the user.
- A plan was shown before any `apply`, and `apply` ran on the user's word.

## Failure modes

| Symptom | Meaning | Do |
|---|---|---|
| `refused: … is the public channel` | production was named | use a testers' channel; releasing is done in the dashboard |
| `refused: the APK changed since the plan` | it was rebuilt | plan again, show it |
| `the age group isn't set` | nobody has said | ask the user |
| signed with the debug certificate | the build used the engine's default key | set the release keystore in the build |
| Meta's tool isn't installed | `apply` needs it | [references/quest.md](references/quest.md#metas-tool) |
| the build is a draft in the dashboard | `--draft`, or Meta held it | publish it to the channel there |

## References

[references/quest.md](references/quest.md): Meta's tool, channels, testers, signing keys, CI, and what's unverified.
