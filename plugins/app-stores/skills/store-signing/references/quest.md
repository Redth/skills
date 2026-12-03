# Meta Quest builds

Meta's pages were read, and its tool's own help (211.0.0, built 2026-10-27), on 2026-12-03. **No real upload has been made
with this skill yet**: the arguments match the tool's help, and the tests use a fake of it.

## Meta's tool

`ovr-platform-util`, from [its page](https://developers.meta.com/vr/resources/publish-reference-platform-command-line-utility/)
(macOS, Linux, Windows). On macOS, check who signed it before running it (`codesign -dv --verbose=2`): Facebook Technologies,
LLC. Then `chmod +x`, and put it on `PATH` or set `OVR_PLATFORM_UTIL`. Nothing here downloads it.

Seen in 211.0.0:

- It contacts Meta before it checks anything, even with `--validate`, so it has no offline dry run. `quest.py plan` is ours.
- **The credential can only be an argument.** `--config` can't read any file, so other processes on the machine can see the
  secret while the tool runs. Upload from a machine you trust, and reset the secret in the dashboard if it leaks.
- It turned away an immersive APK whose launch activity auto-rotates ("APK screen orientation is not landscape"), before
  uploading any of it. The manifest page doesn't mention it. In Unity: Default Orientation, Landscape Left.
- Without an age group the build becomes a draft; `quest.py` always sends one.

## Channels

`alpha`, `beta` and `rc` are there from the start, and you can add more. Production is refused under every name Meta's tools
use for it. Every upload needs a higher version code than the last, and the same signing key as the first: keep the keystore
backed up.

## Testers

In the dashboard: Distribution > Release Channels, the number under Users, then Email Invite Users, or the channel's invite
link ([adding users](https://developers.meta.com/vr/resources/publish-release-channels-add-users/)). 200 a channel by default.

Meta's newer `metavr store share app.apk` uploads a build and prints an invite link, but **without `--app-id` it creates a new
app** ([sharing a build](https://developers.meta.com/vr/essentials/metavr-share-builds/)). This skill doesn't run it.

## CI

Run `check` on every build and `apply` only in a job someone starts by hand. GitHub Actions:

```yaml
on:
  workflow_dispatch:
    inputs:
      channel: { type: choice, options: [alpha, beta, rc], default: alpha }
jobs:
  quest:
    runs-on: macos-latest
    steps:
      # …build and sign the APK, and install ovr-platform-util…
      - run: |
          python3 quest.py plan app.apk --channel "$CHANNEL"
          python3 quest.py apply plan-quest.json --wait
        env:
          CHANNEL: ${{ inputs.channel }}
          META_APP_ID: ${{ vars.META_APP_ID }}
          META_AGE_GROUP: ${{ vars.META_AGE_GROUP }}
          META_APP_SECRET: ${{ secrets.META_APP_SECRET }}
```

Starting the job is the go-ahead, so let only the people who may upload start it. Give the signing key only to the step that
signs, and the app's secret only to this one.

## What's unverified

- A real upload, a real move between channels, and `--wait`.
- Which manifest errors Meta turns away at upload and which only at review. It says all uploads must meet them, and also that
  some that don't may still upload: `--accept` is for that.
- Whether the secret of one app can move its builds (`set-release-channel-build` documents it; not run).
