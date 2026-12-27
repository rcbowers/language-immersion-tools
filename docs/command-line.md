# Command-line tools

These run from a [source install](install-from-source.md).

## Settings

`immersion_settings.py` is the command-line version of the Settings dialog and uses the same saved settings, so the app and every CLI stay in sync (the app picks up CLI changes when you switch back to its window):

```bash
python immersion_settings.py                    # walk through every setting (lists decks/note types from Anki)
python immersion_settings.py show
python immersion_settings.py set deck="2025 Spanish Immersion" note-type=Basic sentence-field=Front translation-field=Back
python immersion_settings.py check              # verify the deck, note type and fields exist in Anki
python immersion_settings.py keys               # every setting you can set
```

## Other tools

There are also some command-line tools in `src/immersion_app/cli`. These will probably be integrated into the main LIT app at some point:

```bash
python -m immersion_app.cli.queue                                    # send queued cards to Anki
python -m immersion_app.cli.subtitles --mode folder --video-folder videos -l es   # Whisper subtitles for a folder
python -m immersion_app.cli.audio "https://youtube.com/watch?v=..."  # download/extract audio
python -m immersion_app.cli.analyze books --types srt pdf            # word-frequency analysis
```
`auto_miner.py` is a terminal tool for mining a batch of words at once. Make a markdown file with words listed under `# <source>` headers, where the source is a PDF, an SRT file or a web URL. It finds each word in its source, lets you pick the example sentence, and then makes the cards. This is nice for if you immersed outside of the LIT app (i.e. in a paper book) and still want to use the LIT auto Anki generation. 

```bash
python auto_miner.py [INPUT_FILE] [--deck "My Deck"] [--source-lang es] [--target-lang en]
```
By default it reads `automine_inputs.md` from the data folder. You can point it at a different file with `IMMERSION_AUTOMINE_FILE`.
