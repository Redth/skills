# Meta Quest headsets: `quest`

**Not yet run on a headset.** `metavr`'s arguments are from [its
documentation](https://developers.meta.com/vr/essentials/metavr-devices-and-apps/), read 2026-12-03. Take one picture first,
look at it, and say what you saw.

The Meta Horizon Store wants at least five different screenshots, 2560×1440, of the app itself with nothing added.

## Setting up

1. [Developer mode](https://developers.meta.com/vr/documentation/native/android/mobile-device-setup/) on, the headset on USB,
   and "Allow USB debugging" accepted inside it. `adb devices` then lists its serial.
2. Meta VR CLI ([install](https://developers.meta.com/vr/essentials/metavr-install/)), by the user's choice: it's theirs to
   install. Without it, `target.capture: "adb"` takes the display as it is, which may be both eyes, or another size.

```json
{ "id": "quest", "platform": "android", "kind": "xr", "driver": "quest", "width": 2560, "height": 1440,
  "target": { "serial": "1WMHEXAMPLE01" } }
```

`serial` is always named, and only when the user says which headset. Nothing on it is changed: no display size, language or
other setting. The app is started, and stopped after.

## Reaching a screen

An immersive app has no buttons to find or tap. `launch` (with `args`), `deepLink`, `wait` (`ms`), `settle` and `script` work,
so the app needs a way to open at a moment: a [screenshot mode](screenshot-mode.md) that loads the scene, stages it, **points the
camera** and holds still. In that mode the app can ignore the headset's own position, so every run takes the same picture.

The boundary, a guardian warning, a menu or a black frame (nobody wearing the headset) is easy to catch by mistake: look at
every picture.

## When the size isn't right

A picture that isn't 2560×1440 fails, and is never resized. Instead:

- have the app render the moment itself at 2560×1440 from a camera where the player's head would be, save it, and bring it in
  with `import_captures.py`. It must be what players see;
- or take it in Meta VR Developer Hub's casting window, at full resolution.

## Trailers

This driver doesn't record. Meta VR Developer Hub records up to 2160p; the headset's own Camera app does 1080p. The store takes
30 seconds to 2 minutes, 16:9, H.264 in an `.mp4`.
