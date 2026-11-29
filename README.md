<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/lockup-white.svg">
    <img src="docs/logo/lockup.svg" alt="BudsDesk" height="72">
  </picture>
</h1>

A desktop controller for **Nothing** and **CMF** earbuds and headphones, on Windows, macOS and Linux.

It talks to the earbuds directly over Bluetooth, using the same protocol as the Nothing X phone app. You don't need a phone or an account, and nothing goes to the cloud.

The app has three modes. **Dashboard** is a bento grid of controls and widgets you can rearrange. **Focus** is a Pomodoro timer. **Play** has small games. On the CMF Buds Pro 2, the case's Smart Dial can run the timer and the games.

<p align="center"><img src="docs/demo.gif" alt="BudsDesk demo: noise control and EQ on the dashboard, the Cells colour and Dark themes, a Focus session with the 3-2-1 start, Snake during a break with the floating timer, the Break's up alert, and running a scene from Ctrl+K" width="640"></p>

<p align="center"><sub>Noise control and EQ → Cells colour and Dark themes → Focus: 3-2-1 start → Snake during the break → Break's up → a scene from Ctrl+K</sub></p>

> Unofficial. BudsDesk is not affiliated with or endorsed by Nothing Technology. "Nothing" and "CMF" are their trademarks.

## Features

**Earbuds and dashboard**
- Battery for each bud and the case, or one reading for headphones, plus in-ear status
- Noise control: ANC (High, Mid, Low or Adaptive, depending on the model), Transparency and Off
- EQ: listening modes or presets, a 3-band custom EQ, and Ultra Bass with levels
- Gesture remapping for each bud, the case **Smart Dial**, and headphone buttons and rollers
- Low lag mode, in-ear detection and Find my buds
- Widgets: a live view of the earbuds, the Smart Dial as a volume knob, Now playing with media controls, Waves (moves with the sound), and a Media tile for your own images, slideshows, videos or YouTube
- Customisable layout: drag, resize, reshape, recolour or hide tiles, or add them back from the Library. There are four themes: Light, Dark, Cells B/W and Cells colour.
- A device picker when more than one Nothing or CMF device is paired, with the last one used remembered
- A tray icon with quick ANC switching (Windows and Linux)

**Focus**
- A Pomodoro timer with focus, short and long breaks, and rounds. It keeps running when the window is in the tray.
- A 3-2-1 countdown when a session starts, a chime between phases, and a distinct sound when a break is over
- A floating timer you can drag anywhere and resize from its corner. It shows in Dashboard and Play while a session is on.
- During a break, press **Play a game while you wait**. When the break runs out, the game pauses and offers **Back to focus** or **Keep playing**.
- Can turn ANC on while you focus, pause music on breaks, and run a scene when focus starts
- On the CMF Buds Pro 2, the Smart Dial runs the timer: press to start or pause, double-press to skip, turn to add or take off a minute

**Play**
- Lane Runner, Snake, 2048 and Tetris, built for the Smart Dial and playable with the keyboard. In Snake, the arrow keys steer, and you can pick Slow, Normal or Fast.
- **Any game** turns the dial into key presses for the window in front, so it works in browser games such as Subway Surfers (Windows)

**Scenes and shortcuts**
- A scene runs several steps with one press: open apps and links, play or pause music, switch noise control, wait
- Run scenes from the Scenes tile, the Ctrl/⌘+K palette, a global keyboard shortcut (Windows), the tray menu, a `budsdesk://scene/<id>` link (which also works from a Stream Deck "Website" key), or `BudsDesk --scene "name"`
- **Auto mode** switches to Focus or Play based on the app in front, for example Play when a game's browser tab is open (Windows)

BudsDesk reads the model from the Bluetooth name and serial number, then shows only the controls that model supports. A model it doesn't know still connects in a safe generic mode with battery, ANC, presets and common gestures.

## Supported models

| Model | Code | Status |
|---|---|---|
| CMF Buds Pro 2 | B172 | ✅ verified on hardware |
| CMF Buds Pro 2 (other SKUs) | B187, B195 | community data |
| CMF Buds, Buds Pro, Buds 2, Buds 2 Plus, Buds 2a | B168, B163, B179/B197, B184, B185 | community data |
| CMF Clip Pro, Neckband Pro, Headphone Pro | B189, B164, B175 | community data |
| Nothing Ear (1), Ear (2), Ear, Ear (3), Ear (3a) | B181, B155, B171, B173, B190 | community data |
| Nothing Ear (a), Ear (stick), Ear (open) | B162/B183, B157, B174 | community data |
| Nothing Headphone (1), Headphone (1) Pro, Headphone (a) | B170, B192, B186/B198 | community data |

"Community data" means the feature table in [`models.py`](models.py) comes from public reverse-engineering work and hasn't been tested on that device here. If you own one, please open an issue with the output of `python tools/probe.py`. That's the fastest way to get a model verified.

## Install

| OS | Download | Then |
|---|---|---|
| **Windows 10/11** | [**BudsDesk-Setup.exe**](https://github.com/Prateek1771/budsdesk/releases/latest/download/BudsDesk-Setup.exe) | Double-click it and follow the steps. No admin rights needed. BudsDesk lands in the Start menu, and you can remove it from *Settings → Apps*. |
| **macOS 12+** | [**BudsDesk.dmg**](https://github.com/Prateek1771/budsdesk/releases/latest/download/BudsDesk.dmg) | Open it and drag BudsDesk onto **Applications**. The first time, right-click the app → **Open**, because it isn't signed. Allow Bluetooth when asked. |
| **Linux (x86_64)** | One command, below | It adds BudsDesk to your app menu and installs the `budsdesk` command. |

Or install from a terminal:

```sh
# Linux
curl -fsSL https://raw.githubusercontent.com/Prateek1771/budsdesk/main/install.sh | sh
```

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/Prateek1771/budsdesk/main/install.ps1 | iex
```

If you'd rather not install anything on Windows, grab the portable [BudsDesk.exe](https://github.com/Prateek1771/budsdesk/releases/latest/download/BudsDesk.exe) and run it. Every build is listed on the [Releases](https://github.com/Prateek1771/budsdesk/releases) page.

### First run

1. Pair your earbuds or headphones in your computer's Bluetooth settings.
2. Open BudsDesk. It finds paired Nothing and CMF devices by itself, and shows a picker if you have more than one.
3. If it says *busy*, close Nothing X on your phone or turn off the phone's Bluetooth. The earbuds talk to one controller at a time, and BudsDesk reconnects on its own.

On Windows 10, you need the [WebView2 runtime](https://developer.microsoft.com/microsoft-edge/webview2/), which Windows 11 already has. On Linux, you need BlueZ (`bluetoothctl`), which most desktop distros ship with.

On Linux, BudsDesk draws its window on the CPU by default, because GPU rendering fails on some setups (NVIDIA on Wayland, VMs). Run `BUDSDESK_GPU=1 budsdesk` to try GPU rendering. If no window appears, please [open an issue](https://github.com/Prateek1771/budsdesk/issues) and include the terminal output.

## Run from source

Requires Python 3.10+.

```sh
pip install -r requirements.txt
python app.py                     # last used, or first paired, Nothing/CMF device
python app.py AA:BB:CC:DD:EE:FF   # or a specific one
python app.py --scene "Coding mood"   # run a scene (in the open copy, if one is running)
python app.py budsdesk://scene/coding-mood
```

- **Linux:** use your distro's Python. Some standalone Python builds are compiled without Bluetooth sockets. The UI runs on Qt WebEngine, installed by `pywebview[qt]`. The tray needs AppIndicator support. Without it, closing the window quits the app.
- **macOS:** Bluetooth goes through IOBluetooth via `pyobjc-framework-IOBluetooth`. Your terminal app needs Bluetooth permission. There's no tray icon on macOS; the Dock icon takes its place.

## Build

```sh
pip install pyinstaller
python -m PyInstaller --noconfirm budsdesk.spec   # or build.bat on Windows
iscc /DVersion=1.0.0 installer.iss               # Windows installer (Inno Setup 6)
```

The output goes to `dist/`. GitHub Actions (`.github/workflows/build.yml`) builds all three OSes on every push and publishes a GitHub Release with the installer, portable exe, DMG and Linux tarball when you push a `v*` tag.

## How it works

| File | What it does |
|---|---|
| `buds.py` | The 0x55 RFCOMM protocol: framing, GET/SET commands, state parsing and reconnects |
| `models.py` | Model identity (SKU and name hints) and the per-model feature and gesture table |
| `platform_bt.py` | Paired-device discovery and RFCOMM for each OS: WinSock, BlueZ or IOBluetooth |
| `app.py` | pywebview window, tray, prefs and the device session |
| `focus.py` | The Focus timer, on the monotonic clock, so it keeps time in the tray |
| `scenes.py` | Scenes: storing them, and running their steps (apps, links, media, noise control, waits) |
| `hotkeys.py` | Global keyboard shortcuts for scenes (Windows) |
| `dial.py` | The Smart Dial as an input for Focus and Play: reads turns from the system volume and holds from low lag, then puts both back |
| `keys.py` | Key presses for "Any game" in Play mode (Windows) |
| `fgapp.py` | Which app is in front, for Auto mode (Windows) |
| `audio.py` | System volume and output level, for the Smart Dial gauge and Waves |
| `nowplaying.py` | What's playing, with media controls, for Now playing and scenes |
| `localserver.py` | Serves the UI on 127.0.0.1. Also passes `--scene` and `budsdesk://` from a second launch to the running copy |
| `ui/` | The dashboard: a single HTML file plus the Cells theme |
| `protocol.md` | Wire format and command reference |

To work on the protocol, use these:

```sh
python buds.py            # protocol self-check against captured frames
python models.py          # model table consistency
python focus.py           # also: scenes.py, dial.py, keys.py, hotkeys.py, fgapp.py, nowplaying.py, localserver.py
python platform_bt.py     # discovery parsers + lists your paired devices
python tools/live_check.py            # live smoke test on real earbuds
python tools/probe.py [MAC] [0xC0xx]  # dump every GET reply (handy for new models)
```

Settings live in `%APPDATA%\BudsDesk` on Windows, `~/Library/Application Support/BudsDesk` on macOS, and `~/.config/budsdesk` on Linux.

## Credits

Protocol and model research builds on these community projects:
- [radiance-project/ear-web](https://github.com/radiance-project/ear-web)
- [oneydef/EarA-linux](https://github.com/oneydef/EarA-linux)
- [SoaOaoS/something-x](https://github.com/SoaOaoS/something-x)

The B172 commands were confirmed live on hardware.

The logo (an earbud that is also a lowercase **b**, with its speaker in the counter) was designed with the [logo-design skill](https://github.com/kaankiziltug/logo-design-skill) (MIT). The wordmark is set in [Space Grotesk](https://github.com/floriankarsten/space-grotesk) (OFL) and converted to outlines. The source files are in [`docs/logo/`](docs/logo/), including [`concepts.png`](docs/logo/concepts.png), which shows the other directions explored.

The UI fonts are [Doto](https://fonts.google.com/specimen/Doto), [Space Grotesk](https://fonts.google.com/specimen/Space+Grotesk), [Space Mono](https://fonts.google.com/specimen/Space+Mono), [Inter Tight](https://fonts.google.com/specimen/Inter+Tight) and [JetBrains Mono](https://www.jetbrains.com/lp/mono/), all under the SIL Open Font License. They ship in `ui/vendor/fonts/`, so the app looks the same offline.

The Cells theme uses [d3-weighted-voronoi](https://github.com/Kcnarf/d3-weighted-voronoi) and [d3-voronoi-map](https://github.com/Kcnarf/d3-voronoi-map) (BSD-3) along with parts of d3 (ISC/BSD). Their licences are in [`ui/vendor/LICENSES.txt`](ui/vendor/LICENSES.txt).

## Contributing

Bug reports, model data and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run the self-checks and what a pull request needs. If you own a model marked "community data", the output of `python tools/probe.py` in an issue helps the most.

## License

BudsDesk is released under the [MIT License](LICENSE). Bundled third-party code and fonts keep their own licences, listed in [`ui/vendor/LICENSES.txt`](ui/vendor/LICENSES.txt).
