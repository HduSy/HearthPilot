# Heartpilot app icon — Compass Flame

Generated with the SVG Logo Designer workflow (three concepts explored; Concept A selected).

## Selected concept

**Compass Flame** — a gold flame on a dark navy rounded square, framed by a compass ring and a mint accent arc.
The flame is the Hearth side; the compass ring and two-tone needle are the pilot side.
It stays readable at small icon sizes because the flame is a single, bold silhouette.

## Palette

- Night navy: `#1c2843` → `#101828` → `#080d17`
- Ember gold: `#ffeaa7` → `#ffd166` → `#f59f12`
- Signal mint: `#5be8c4` → `#06b58b`
- Ring: `#33425c`, tick marks `#90a0bc`

## Files

- `hearthpilot-icon.svg` — master vector, 1024 × 1024 viewBox
- `hearthpilot-icon-1024.png` — 1024 px transparent PNG
- `HearthPilot.icns` — compiled macOS app icon
- `HearthPilot.iconset/` — source icon set for `iconutil`
- `concepts/` — three explored directions (Compass Flame, North Star, Winged Flame)

## macOS app

The compiled ICNS is installed at `HearthPilot.app/Contents/Resources/HearthPilot.icns`
and referenced by `CFBundleIconFile` in the app bundle `Info.plist`.

```sh
sips -z 512 512 hearthpilot-icon-1024.png --out HearthPilot.iconset/icon_512x512.png
iconutil -c icns HearthPilot.iconset -o HearthPilot.icns
```
