# Watchface

A watchface for the Xiaomi Smart Band 9. Big time, weather, steps, and two arcs along the screen edges: battery on top, heart rate at the bottom.

![Three bands: at rest, during a workout, and with a low battery and no phone](.github/preview.png)

[Live preview](https://pavelkorolevxyz.github.io/watchface/). It draws the same images the band gets.

## Features

- Time in Geist Mono, weekday above it, date below it as `DEC 06`.
- Temperature, and a colored word for rain, snow or a storm. Clear, cloudy and fog show no word.
- Steps.
- Battery arc on top. It turns red below 20% and shows the percent under the arc.
- Heart rate arc at the bottom, 40 to 180 bpm. White at rest. During a workout it takes the color of the band's heart rate zone, from fat burning up. In the warm-up zone it stays white. The number shows from 70 bpm.
- `NO PHONE` in red when Bluetooth drops.
- An always-on screen with the weekday, time and date.

Both arcs sit on a gray track, so you always see the whole scale.

## Install

Download `watch.face` from the [latest release](https://github.com/pavelkorolevxyz/watchface/releases/latest).

Mi Fitness does not install third-party faces, so you need [Gadgetbridge](https://gadgetbridge.org/). Pair the band with it first; for Xiaomi bands that takes the band's auth key, see the Gadgetbridge docs. Then open the `.face` file with Gadgetbridge, or pick it in Gadgetbridge's App Manager, and confirm the install.

### Weather

Gadgetbridge sends weather only if a weather app feeds it, for example [Breezy Weather](https://github.com/breezy-weather/breezy-weather). Without one the temperature stays empty. If you prefer to keep Mi Fitness as the band's app, you can lend the band to Gadgetbridge only for the install. Only one app can talk to the band at a time, and Android's Bluetooth permissions decide which:

```sh
MI=com.xiaomi.wearable
GB=nodomain.freeyourgadget.gadgetbridge
# hand the band to Gadgetbridge
adb shell am force-stop $MI
for p in BLUETOOTH_CONNECT BLUETOOTH_SCAN; do
  adb shell pm revoke $MI android.permission.$p; adb shell pm grant $GB android.permission.$p
done
# connect in Gadgetbridge, install the face, then give the band back
adb shell am force-stop $GB
for p in BLUETOOTH_CONNECT BLUETOOTH_SCAN; do
  adb shell pm revoke $GB android.permission.$p; adb shell pm grant $MI android.permission.$p
done
```

Mi Fitness keeps the installed face and sends weather to it.

## Compatibility

Only the Xiaomi Smart Band 9, 192×490. Tested on one band. Two things come from Mi Create's documentation and were not seen on a real band yet:

- the order of heart rate zones in data source `1022` (1 limit, 2 anaerobic, 3 aerobic, 4 fat burning, 5 warm-up);
- weather codes other than the few the probe face caught.

If a color or a weather word looks wrong on your band, please open an issue.

The face is in English, shows 24-hour time and degrees as the band sends them.

## Build

You need [uv](https://docs.astral.sh/uv/) and Make. Pillow's wheels bring libraqm and HarfBuzz, but FriBiDi has to come from your system (`libfribidi0` on Debian and Ubuntu, `fribidi` on Arch and in Homebrew).

```sh
git clone --recursive https://github.com/pavelkorolevxyz/watchface
cd watchface
make face        # dist/watch.face and dist/preview.png, checked with the Gadgetbridge parser
make test        # renders fixed states and compares them with tests/golden
make site        # draws the face 3× bigger into site/face; open site/index.html
```

The band keys installed faces by id, so every release needs a new one. To release, add a section to [CHANGELOG.md](CHANGELOG.md) and push a `vMAJOR.MINOR.PATCH` tag. The tag builds the release with an id made from the version, `v1.2.3` gives `167010203`. Local builds use `167210080`; pass another with `make face FACE_ID=167210081`.

## How it works

`face/make_face.py` draws every image the face needs with Pillow and writes a [Mi Create](https://github.com/ooflet/Mi-Create) project. [miband9-face-packer](https://github.com/brigealong/miband9-face-packer), a submodule in `tools/`, compiles the project into a `.face`.

The band cannot hide or recolor a widget on a condition, so every "show only when" is an image list indexed by a data source. The heart rate arc, for example, is a full arc in the zone color under a mask that changes with the bpm. `face/simulate.py` picks images the way the band does, and the tests and the showcase use that. For the showcase the generator draws the same layout 3 times bigger (`--scale 3`), so the page stays sharp.

| Source | Value |
|---|---|
| `0811` `1011` | hours, minutes |
| `2012` `1012` `1812` | weekday (0 is Sunday), month, day |
| `2031` `3031` | temperature, weather code |
| `0841` | battery, % |
| `0822` `1022` | heart rate, heart rate zone |
| `0821` | steps |
| `2041` | Bluetooth connected |

```
face/            generator and simulator
assets/          fonts and icon masks the generator uses
tests/           rendered states and their reviewed references
site/            the showcase page
tools/           packer submodule, icon renderer, site export, probe face
```

`tools/probe/make_probe.py` builds a test face that prints raw data source values. It answered most questions about how the band behaves.

## Licenses

The code is MIT, see [LICENSE](LICENSE).

- [Geist and Geist Mono](https://github.com/vercel/geist-font), SIL Open Font License 1.1, see [assets/fonts/OFL.txt](assets/fonts/OFL.txt).
- Battery, heart and the showcase's weather icons from [Phosphor](https://phosphoricons.com/), MIT, see [assets/icons/LICENSE](assets/icons/LICENSE).
- [miband9-face-packer](https://github.com/brigealong/miband9-face-packer), MIT.

Xiaomi and Mi Band are trademarks of Xiaomi. This project is not affiliated with Xiaomi.
