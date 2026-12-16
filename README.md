# SoundSeek

Find sounds inside your own audio and video files. **Describe** the sound ("dog barking", "applause", "siren") or give an
**example clip**, and SoundSeek lists the files and the exact minute and second where it hears something similar.
Everything runs on your computer. The sound AI is included (16 MB), so there is nothing to download and no internet is needed.

## What it does

- Add folders (or single files) of audio **and video** (mp3, wav, flac, m4a, ogg, mp4, mkv, mov ...). SoundSeek listens to them once
  and remembers what it heard (in its own folder, never next to your files). After that every search takes a moment.
- **Describe the sound.** Type everyday words ("rain", "baby crying", "door knock", "piano"). It understands about 500
  sound types and forgives small typing mistakes. "Sound types..." shows the whole list.
- **Find sounds like an example clip.** Choose a clip, or select results you like and press "Find more like this". This also
  works for sounds that have no word (a can opening, a mouse click).
- Results show the file, **where** in it (for example `12:40 - 12:46`), a match percentage, and what the AI hears. Double-click to play from there.
- The **slider** sets how strict it is. **Copy files to...** copies the matching files (originals untouched). **Save list** writes a .csv.
- Only new or changed files are listened to again. Dark mode: View > Theme.

<img width="1920" height="1051" alt="ss11" src="https://github.com/user-attachments/assets/e58a9f6a-dd16-47d3-9358-29d1a7704f9e" />

## How to run it (Windows)

1. Double-click `install_and_run.bat` the first time. It makes a private Python environment (downloading a private Python 3.12
   if yours is missing or too new; no admin rights needed), installs what is needed, and starts SoundSeek.
2. Next time, double-click `run_soundseek.bat`.
3. For a normal program (`SoundSeek.exe`), double-click `build_exe.bat`; the result appears in `dist\SoundSeek`.

There is also a text-only version: `.venv\Scripts\python.exe -m soundseek.cli index "D:\Sounds"` and then
`... -m soundseek.cli search "dog barking"` (or `search --like example.wav`).

## How well does it work? (measured, so you know what to expect)

I tested with 200 short labelled clips (50 kinds of everyday sound, 4 clips each, the public ESC-50 collection; not included here):

| Search | Result |
|---|---|
| Typing a word: is the right clip among the 4 best of 200? | 62% of the time on average. 14 of the 50 sound types were perfect, 28 had at least 3 of 4 right |
| Typing a word: is the right clip somewhere in the best 10 of 200? | about 8 out of 10 |
| Example clip: are the 3 best matches the right kind? | 60% (guessing would give 1.5%) |

Good at: dogs, cats, birds, rooster, siren, baby crying, laughing, sneezing, clapping, door knocks, keyboards, engines, rain/thunder/wind, music, speech.
Weaker at: sounds that are quiet, short or similar to others (rain vs. running water vs. ocean waves; engine vs. helicopter vs. airplane).
**Some sounds have no word in the AI's list** (can opening, mouse click, drinking). For those use an example clip.
Percentages are a guide, not a probability: always listen to the first results.

## Limits

- The AI listens to 16 kHz audio in half-second pieces. Very short sounds (a single click) and sounds buried under louder ones are hard.
- It knows 521 sound types (Google's AudioSet list). You cannot search for sentences like "a man shouting about the weather" and it does not
  recognise speech content (that is what SayScript is for).
- It cannot tell *whose* voice or *which* dog.
- Listening is much faster than playing: the AI itself handles an hour of sound in a few seconds, so reading the files (especially video) is what takes time, roughly a minute or two per hour of sound on an ordinary computer.
- Notes take about 15 MB per hour of sound in `%APPDATA%\SoundSeek\index`.

## Files

`soundseek/model.py` (the AI), `words.py` (words to sound types), `index.py` (what was heard), `search.py` (scoring), `engine.py`, `ui.py`.
`python -m pytest tests` runs the tests (needs `pip install -r requirements-dev.txt`).

Licence: MIT for the code. The bundled YAMNet model is Apache-2.0 (see NOTICE.md).
