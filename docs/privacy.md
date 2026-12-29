# Privacy

Language Immersion Tools has no account, no ads and no tracking. The developer receives nothing from the app.

## What leaves your computer

| When | What is sent | To |
| --- | --- | --- |
| You translate and no offline pack is used | The word, phrase or sentence | Google Translate, or DeepL if you entered your own key |
| *Translate the new words of a page ahead of time* is on, and no offline pack is used | The words of the page you are on | Google Translate |
| You download a language pack | Which pack | Hugging Face |
| You use a web page as a source in Lookup | A normal page request | That website |
| The installed app starts | A question for the latest version number, nothing about you | GitHub |
| You generate subtitles for the first time (source install) | Which speech model | OpenAI's download server |

As with any connection, these services see your internet address. Google's and DeepL's own privacy terms apply to what they receive.

**To send no text at all**, choose *Offline only* in *Settings → Translation* and download the pack for your languages. The version check can be turned off in *Settings → General*.

Reading text from the screen and generating subtitles both happen on your computer. Cards go to Anki on your computer; if you use AnkiWeb, Anki syncs them there.

## What is kept on your computer

Settings, reading places, statistics, words you have met or marked, waiting cards, backups, and log files. *Words in a book or show* also keeps the different words of what you counted, each with an example sentence, and the words on your cards. Those stay on your computer too, and are left out of backups. With the *Immersion log* switched on, the app also keeps what you did in the last 7 days until you log it: titles, times, pages and words. *Log immersion* writes that into the notes folder you chose, and copies of the changed notes stay in `note-copies`. If that folder is synced, the notes go where you sync them. Logs can contain words and sentences you translated and the names of files you opened. *Settings → Data* shows the folder. You can delete it whenever the app is closed; that also erases your settings and history.

## The Android app

It has no account, ads or tracking either.

- **Translations:** the word or sentence goes to Google Translate. Without internet, Google's ML Kit translates on the phone; its language models are downloaded from Google the first time. ML Kit also sends Google technical figures about its own use, such as speed and errors, but not your text or photos.
- **Photos** are read on the phone. They are not sent anywhere.
- **Cards** are read from and added to AnkiDroid on the phone.
- **Listening** uses the phone's own text-to-speech. Which one that is, and whether it uses the internet, is up to your phone's settings.
- **Kept on the phone:** books you opened and your place in them, the different words of the books you counted, the words on your cards, words you marked, waiting cards, settings, and the immersion log until you save it to your notes folder. Files with your marks are written only where you choose.

## Problem reports

*Tools → Report a problem* shows you the whole report before anything happens. It has the app version, your system, the mode and languages, and where in the code recent errors happened. Log messages are left out, because they can contain what you were reading. The app only copies the report and opens GitHub: you decide whether to post it. Reports on GitHub are public.
