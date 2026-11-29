# Contributing to BudsDesk

Thanks for helping. Bug reports, model data and pull requests are all welcome.

## Run it from source

You need Python 3.10 or newer.

```sh
pip install -r requirements.txt
python app.py
```

Each Python module has a self-check you can run on its own. CI runs the same list on Windows, macOS and Linux:

```sh
python buds.py
python models.py
python platform_bt.py
python audio.py
python localserver.py
python nowplaying.py
python focus.py
python scenes.py
python hotkeys.py
python dial.py
python keys.py
python fgapp.py
```

The UI is `ui/index.html` (the Light and Dark themes), plus `ui/blob.css` and `ui/blob.js` for the Cells themes. If you change the UI, check it in all four themes and at a narrow window (the window's minimum is 420×560).

## Add or verify an earbud model

Most models come from public reverse-engineering and haven't been tested here. If you own one, run:

```sh
python tools/probe.py
```

Then open an issue with the output and the model name. That's the fastest way to get a model verified or fixed. Model data lives in `models.py`.

## Pull requests

- Keep one topic per pull request.
- A feature that needs a platform library has to stay optional. If the library or tool is missing, the module reports `available = False` and the app keeps working. It must never crash at startup.
- If you add a module, add its self-check (an `assert`-based `if __name__ == "__main__":` block), list it in `.github/workflows/build.yml`, and add it to `hiddenimports` in `budsdesk.spec`.
- Bundled third-party code and fonts go in `ui/vendor/`, with their licence in `ui/vendor/LICENSES.txt`.

By contributing, you agree that your work is released under the [MIT License](LICENSE).
