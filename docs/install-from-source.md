# Install from source

You need this on macOS and Linux, and on Windows if you want to generate subtitles.

- Python 3.11 or newer.
- FFmpeg on your `PATH`, only for generating subtitles and the audio tools.

```bash
git clone https://github.com/rcbowers/language-immersion-tools.git
cd language-immersion-tools
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Optional extras:

```bash
pip install -r requirements-screen.txt    # text recognition for Screen Miner
pip install -r requirements-media.txt     # generating subtitles (needs FFmpeg)
pip install -r requirements-offline.txt   # only for language pairs without a downloadable pack (PyTorch, several GB)
```

## Run

```bash
# Windows
run_immersion.bat
# any platform
python -m immersion_app.app
```

## The `immerse` command

`pip install -e .` in your virtual environment provides `immerse`. On Linux you can instead link the launcher script onto your PATH, which works without activating the environment:

```bash
ln -s "$PWD/run_immersion.sh" ~/.local/bin/immerse
```

| Command | Opens |
|---|---|
| `immerse` | The start page |
| `immerse screen` | Screen Miner |
| `immerse read [file]` (or `book`) | Reading; your latest document if no file is given |
| `immerse video [file]` (or `watch`) | Video; your latest video if no file is given |
| `immerse lookup` | Lookup |
| `immerse help` | The list of commands, in the terminal |

See also the [command-line tools](command-line.md).

## Working on the code

[AGENTS.md](../AGENTS.md) is the short guide to the code, [architecture_design_readme.md](architecture_design_readme.md) the rules it follows, and [architecture.md](architecture.md) says where things are kept. `pip install -r requirements-dev.txt`, then `python -m pytest`.

The Windows installer is built by `packaging/build.ps1`. `LanguageImmersionTools --self-test report.txt` checks that nothing is missing from a packaged app; the release workflow runs it on the installed one.
