# Changes

What is new for you in each version. The newest one is on top.

## 1.0.0 beta 6 (January 2027)

This is a beta: please [tell us](https://github.com/blad-dev/snappy-audio-editor/issues) what goes wrong or could be better.

**New: speech recognition (experimental)**

Everything is recognized on your computer; your recordings are sent nowhere. The model for a language is downloaded once, at its first use or in Settings. Please check what was recognized: no model is free of mistakes.

- Transcribe writes what is said into a field or to the clipboard. An empty field gets the text at once. If the field has words, you see the text first, can correct it, and then add it or put it in their place. Sounds and pictures in the field stay.
- Check text compares the words of a card with its recording, says how much matches and marks what differs.
- The words can stand under the pitch curve, each where it is said, and the word you hear lights up. Transcribe's arrow shows and hides them. If they get too tight, zoom in, or give them two lines in Settings → General.
- Batch can transcribe many notes. Fields that have words are left out, unless you let it add the text at their end.
- Japanese text gets the readings of its kanji: in square brackets if your cards use Anki's furigana filter, otherwise above the kanji. A dictionary adds them, so check them, too. You can switch them off in Settings → General.
- In Settings → General you choose your languages and a model for each: TinyASR (small and fast), or Parakeet or Cohere Transcribe, which make fewer mistakes but need 0.5 to 2.2 GB of disk and more memory. The list says how many words in 100 each gets wrong. A download can be canceled there; the next one goes on where it stopped.
- The large models can work on the graphics card, if you switch that on. It needs another download. If the card cannot do it, the processor does.

**New in the graph**

- If you are zoomed in and a border of your selection lies outside the view, its handle waits at the edge: a dashed one with an arrow. Drag it to where you want to cut, without zooming out first. Its tooltip says where the border is now.

**For finding bugs**

- The log now also has the editor's steps in their order: which field was saved or left, which note was shown, and which edit came when. It contains names and folders of files and the numbers and text lengths of notes, but never a note's text. A bug report contains the latest part of it, without your user name. Nothing is sent by itself, only when you send a report. You can switch this off in Settings → Diagnostics & About → Enable debug logging.
- Experimental versions only: for testers, the same page offers to log the texts of notes, too. It is off unless you switch it on, and your bug reports, which are public on GitHub, then contain these texts.

## 1.0.0 beta 5 (January 2027)

This is a beta: please [tell us](https://github.com/blad-dev/snappy-audio-editor/issues) what goes wrong or could be better.

**New**

- Denoise → Dialogue, known from Anki Audio Quick Editor 2.0, takes the speech in films and series out of music and noises. In our tests it does that clearly better than Voice without music. It takes about as long as the sound itself, on older computers longer, and short shouts can get lost. If it loses much of the voice, as it can with a strong echo, it says so and your sound stays as it was; **Use it anyway** takes the result all the same. The first use downloads its model once (81 MB); your audio stays on your computer.
- De-reverb, known from Anki Audio Quick Editor 2.0, takes the echo of a room or church out of speech. Standard (DeepFilterNet) makes the pauses between the words quiet and removes noise, too; Gentle (WPE) takes out only some of the echo and changes the voice least; Strong does both. The voice stays as loud as it was; if you want the sound exactly as the method leaves it, switch off Settings → General → De-reverb → "Keep the voice as loud as before". It has a button of its own and is also in Batch, presets and triggers. Your audio stays on your computer, and nothing is downloaded.
- After Denoise, the voice is as loud as before. Until now it became quieter, in recordings with a strong echo by a lot. If you want the sound exactly as the noise removal leaves it, switch off Settings → General → Denoise → "Keep the voice as loud as before". If a noise removal ever makes up a loud sound, it is turned down to the loudness of the recording.
- If an edit ever makes a sound much louder than it should, the result does not play by itself: a line tells how much louder it is, so that you can lower your volume first. Play plays it, and Undo brings the old sound back.
- The audio editor folds to one slim line: an arrow, Play and the file's name. The arrow is the first thing in the toolbar; a click on the line opens the editor again. It holds for all sounds until you change it. You can also choose it in Settings → General, and give it a key in Settings → Shortcuts.
- When you close one of Anki's fields, its audio editor goes away with it, and the sound still plays. Both can be changed in Settings → General.

**Repaired**

- In the new editor that Anki 26 offers to try, no letter is lost and the caret stays where it is when something else, such as a sync or another window, changes the note just as you begin to type. Anki itself loses them there.
- A trigger that you make for edited notes no longer changes the sound of a note that you had edited before you made it. This could happen when you then edited another note.
- On Macs with macOS 12.0 to 13.2, the audio engine starts. Until now it needed functions that macOS has only since 13.3.
- On Linux, the add-on's audio engine takes much less memory after Denoise: under 30 MB instead of up to 120.

## 1.0.0 beta 4 (January 2027)

This is a beta: please [tell us](https://github.com/blad-dev/snappy-audio-editor/issues) what goes wrong or could be better.

**New**

- A card's sounds now play by themselves also when you edit it during a review, and when a note that has sounds is opened in Add, as with Create Copy. While you see only the question, only the question's sounds play, now in the browser, too. Settings → General → Play turns it off for each window.
- Graph → Speaker's voice → Auto (experimental) finds the range of the voice by itself. In our tests, very low and very high voices that Normal voice misses are drawn right.
- Settings has a search (Ctrl+F): it shows what matches from all tabs, to be changed right there, and allows typing mistakes.
- After an error that the add-on did not expect, a window shows a report that you can post on GitHub or copy. Nothing is sent by itself. It opens at most three times until Anki is closed, and never twice within a minute; Settings → Diagnostics & About changes that and lists all errors.
- Another language chosen in Settings shows at once, also in open editors, no longer only after Anki is started again. What you have typed and the history of your edits stay.

**Repaired**

- Undo offers older edits of a sound again after the fields of its note type have changed their order, or after the Anki folder has been moved or renamed.
- When the disk was full and Anki could not store what you typed or undid in a note, it is stored once there is room again, as long as Anki stays open and the note has not been changed elsewhere since. Before, it was lost as soon as the editor showed another note.
- An error in the first moments after Anki's start is now in the log, too.
- When you leave a field or Anki's window while a sound is being edited and come back with the keyboard, what you type no longer lands in the sound's name. The card had lost its sound then, though no file was lost. The cursor also stays between the same letters if you leave the window in the very moment the edit arrives.
- "Remove again" after Copy Region or Copy to field leaves the sound file in the media folder, so Anki's own Undo brings the sound back with it. Before, the card then had a sound whose file was in Anki's trash. Tools → Check Media finds the file when no note uses it.
- On a busy computer, the line on the graph now stands exactly where the sound was paused.
- Removing a recording from the graph leaves its file in the media folder when another note uses it, and also when Undo's history cannot be read and nobody can say whether Undo needs it. This settles the known issue of beta 3.
- When Pause was pressed in the very moment a selection had finished playing, the next Play started at the beginning of the clip instead of the selection. On busy computers this could also happen shortly after.
- In the new editor that Anki 26 offers to try, an edit no longer writes over what came into the note from outside, for example by a sync, in the split second before it. We found this with new tests; nobody has reported it.
- In the same editor, text and tags of one note can no longer get into the next one. On a slow computer, Anki itself could store them there when you left a field or the tags in the moment in which it went on to another note.
- In the same editor, a tag typed right after a field is no longer lost when you close the window at once on a slow computer. Anki itself can lose it there; our protection against that had a gap.
- On a slow computer, Redo no longer stays gray now and then after you undo an edit from an earlier session.
- In the same editor, letters are no longer lost when a trigger, a sync or another window changes the note while you type into it: both come together.
- In the same editor, letters that you type while a sound is being edited are no longer lost on a very slow computer, nor on a Mac when you close the window at once.
- Share uploads only the recording that you see. If another sound had just taken its place in the field, that one was uploaded.
- Batch no longer writes the graph or the new sound of a recording that you replaced in the note while it ran. It names these notes in its log.
- Undo no longer puts an older recording in the place of a file that another program has replaced under the same name.
- A graph that fails while the same sound is being edited no longer unlocks the toolbar before the edit has ended.
- In the same editor's Add window, the edits of an added note can be undone also when the collection holds a note whose number lies in the future, such as from a computer with a wrong clock.
- The graph says that it records on time also while Anki is busy storing a note. Until now your voice was recorded already, and the graph still looked as if it waited.
- An edit that hangs in the audio engine ends with a message after 20 minutes also while other edits go on.
- Should the audio engine ever answer with nonsense, the edit fails with a message, and the next one works. No sound file of yours can be touched by it. We found this with new tests; nobody has reported it.

**Known so far**

- De-reverb and Denoise → Dialogue of Anki Audio Quick Editor 2.0 are not in it yet.

## 1.0.0 beta 3 (January 2027)

This is a beta: please [tell us](https://github.com/blad-dev/snappy-audio-editor/issues) what goes wrong or could be better.

**New**

- Edits you make in the Add window can be undone after the note is added, too: open the note in the browser and click Undo. Before, the history ended with Add.

- Anki's Tools → Check Media no longer takes your originals away: it leaves the original of each edited sound and its last three versions, and its report says how many. Settings → General → Undo changes the number or turns it off. Versions in between can still be deleted; Undo then goes on to the next one that is there.

- A selection that has played starts again where you clicked, or at the first part of it that you see when you have zoomed in, no longer always at its start. So you can trim the end of a long recording without selecting and zooming each time. Settings → General → Play has three other ways, also the old one.

**Repaired**

- The button no longer stays on Pause after a sound has ended, and Repeat no longer stops by itself. This happened very rarely, on busy computers, when the browser inside Anki did not report the end.
- In the new editor that Anki 26 offers to try, letters are no longer lost and the caret no longer jumps to the end when you type on after a short pause or while the sound is being edited. Anki itself loses them there, because it reads the note again each time it has saved it; with this add-on it does so only when something else has changed the note.
- In the same editor, a tag typed right after a field is no longer lost on a busy computer. Anki sends the field and the tag at the same time there, and the older one could be stored last.
- Add no longer takes the old sound when you press it right after an edit button while the computer is busy.
- Zooming out of the graph shows the whole recording again, also one longer than about 12 seconds. Before, the button and the mouse wheel stopped earlier.
- When the disk is full, an edit now says so in plain words. Before, it showed an error of Anki's database. The note was and is left as it is.
- A closed editor window no longer stays in memory until Anki is closed.
- The editor's buttons no longer stay locked at "Downloading audio engine… 0%" when the engine arrives in the very second you open the editor.
- "Remove again" after Copy Region or Copy to field, and removing one of your recordings, no longer move a sound to Anki's trash that another note still uses or that Undo needs. If this has happened to you, Tools → Check Media → "Restore Deleted" brings the sound back, as long as the trash has not been emptied.
- Edits made in the Add window can still be undone after you have wanted to quit Anki, pressed Cancel and then added the note.
- When Undo cannot go back because the earlier sound file has been deleted, it says so. Before, it blamed a missing database in Anki.
- Check Media also leaves the original of a sound that you have edited in an Add window that is still open.
- Check Media no longer lists the sound of an edit that you made less than a second before, or that finished while Check Media was running. Delete Unused would have moved it to Anki's trash. We found this with our tests; nobody has reported it.

**Known so far**

- If another sound has taken the place of the one you see in a field, and the toolbar does not show it yet, Share uploads that other sound. This is also so in beta 2. The repair comes with beta 4.
- Batch: if you replace a note's sound while it runs, the graph or the preset's result can still be the one of the old sound. This is also so in beta 2. The repair comes with beta 4.
- If another program replaces an edited sound file under the same name, Undo does not notice it, and puts the older sound in its place. This is also so in beta 2. The repair comes with beta 4.
- If a graph fails while the same sound is being edited, the toolbar is unlocked before the edit has ended. This is also so in beta 2. The repair comes with beta 4.
- Removing a recording from the graph, or a copy with "Remove again", can move its file to Anki's trash although another note uses the same file. Tools → Check Media → Restore Deleted brings it back. The repair comes with beta 4.
- If you leave the field or the window while an edit runs and come back with the keyboard, letters that you type can land in the sound's name. No sound file is lost: delete the letters. The repair comes with beta 4.
- In Anki's new editor: if you type while an edit is being stored, and that takes longer than 3 seconds (a very slow computer, or a Mac when you close the window at once), the letters typed in that time can be lost. This is also so in beta 2. The repair comes with beta 4.
- De-reverb and Denoise → Dialogue of Anki Audio Quick Editor 2.0 are not in it yet.
- Undo no longer offers older edits of a sound once the fields of its note type have changed their order, or once the Anki folder has been moved or renamed. Your notes and sounds are not affected. This will be repaired next.

## 1.0.0 beta 2 (December 2026)

This is a beta: please [tell us](https://github.com/blad-dev/snappy-audio-editor/issues) what goes wrong or could be better. After the update the add-on downloads its new audio engine once, about 80 MB.

**New**

- Mouth De-click takes short mouth clicks out of speech, with the three filters of Anki Audio Quick Editor 2.0. It is a button of the toolbar, an operation in Batch, and a step for presets and triggers.
- Drag a zoomed graph sideways with the right mouse button. With Shift, the right button moves the selected part instead, at the same length, and the graph goes along at its edge.
- Cancel a selection in the graph with the X at the end of its small toolbar, with Esc, or in its right-click menu. Undo brings it back.

**Cutting and the graph are exact**

- What you hear of a selection is exactly what the cut file holds, in every format. Before, the sound before the cut could start up to 30 ms beside the selection and end a little late.
- The graph of an MP3 lies exactly on its sound. Before, it was drawn 14 to 66 ms beside it, so a border you set by eye was that far off. Pitch Hum of an MP3 now fits its sound, too.
- Some files can't be played to their end in Anki, such as an MP3 joined from a mono and a stereo one. With a cursor or a selection in such a file, the editor now says so. Your edits use all of it.

**Undo and Redo**

- After Ctrl+Z in the browser, which can take back several sound edits at once, the Redo button makes them again one by one. Before, both Undo and Redo were off then.
- Redo also works after you left a note of your collection or closed Anki, and after Undo went back to edits of an earlier day.
- With several sounds in a field, Undo of one also works after another one was removed.
- **Undo has a new key on Linux and Windows, Ctrl+Shift+B**: Ctrl+Shift+Z is Redo for text and in Anki, and does that again. On a Mac nothing changes, and keys you chose yourself in Settings stay.

**Playing, adding and files**

- Only one sound plays at a time, also with several windows open: the newest one, and the one before it stops. This includes the sounds of the card you review.
- When you press Add while a sound is still being made, Anki waits for it and adds the note with the new sound. Before, the note got the old one.
- Edited files keep the letters of their name in every language: `日本語.wav` becomes `日本語__aqe_….wav`. Before, only a to z stayed, and it became `audio__aqe_….wav`.
- When you import from Anki Audio Quick Editor, a message names the presets and triggers that can't come along because they use functions this add-on does not have.
- If the audio engine ever hangs, Anki stays usable, and after 30 seconds the engine is started again and a message says so. Before, that took 20 minutes.
- Stop also appears for a long edit that you started with a keyboard shortcut.

**Repaired**

- In the new editor of Anki 26.11, a tag is no longer lost when you click an edit button right after typing in a field and then adding the tag.
- In Anki's new editor, a number typed in one of our menus while the note is being saved no longer lands in the note itself, even in the middle of a sound's name.
- The buttons no longer stay locked at "Still processing" when one field's graph fails while an edit starts and you press a button of another field.
- The graph no longer reports "The input has no audio stream" for a sound that is fine, when a newer graph had just taken its place.
- When another program or window changes a field just as you leave it, an edit you make right afterwards no longer brings the old text back.

**Known so far**

- De-reverb and Denoise → Dialogue of Anki Audio Quick Editor 2.0 are not in it yet.
- Edits you make in the Add window can't be undone once the note is added.
- In the new editor that Anki 26 offers to try, Anki itself can lose a letter on a very slow computer when you type right after something was saved.
- Very rarely, on a busy computer, the button stays on Pause after a sound has ended, or Repeat stops by itself. Nothing is lost: press Pause, then Play. This will be repaired in beta 3.
- Right after the installation or an update: if you open the editor in the very second the audio engine arrives, the buttons can stay locked at "Downloading audio engine… 0%". Close the window and open it again. This will be repaired in beta 3.

## 1.0.0 beta 1 (December 2026)

This is a beta: everything is there and tested by programs, but few people have used it so far. If something goes wrong or could be better, please [tell us](https://github.com/blad-dev/snappy-audio-editor/issues).

The first version under the name Snappy Audio Editor. It is written anew, based on [Anki Audio Quick Editor](https://github.com/ganqqwerty/anki-audio-tools) by Iurii Katkov, as it was in July 2026 (a test version of 1.9). What that add-on got later is not in it: De-reverb, Mouth De-click and Denoise → Dialogue. At its first start it offers to take over that add-on's settings, presets, triggers and undo history.

**Faster, and the same everywhere**

- One audio engine that stays ready takes the place of the separate programs. It has FFmpeg, Praat and the noise removers built in, for Linux, Windows and macOS.
- An edit that takes long can be stopped.

**New for your cards**

- Same Loudness: no card is louder than the next. Before, only the export could do that.
- Copy the selected region or the whole file beside the clip or into another field, also with a right-click, and remove the copy again.
- Slower and faster playback at the same pitch, from 7 to 1600 %, without changing the file.

**New for practising**

- The graph shows by itself from the start, so you can play from any point and cut at once. Before, that was an option that was off. You can turn it off in Settings, at the Graph button. Settings taken over from the old add-on stay as they were.
- When you open a card in the browser, its sounds play by themselves, each once. You can turn that off in Settings, at the Play button.
- Play plays a sound once. To hear it again and again, turn on Repeat in the menu beside Play, or for good in Settings.
- The record buttons are shown from the start, and Record draws the graph by itself.
- Your recording starts where the speaker's voice does, and can be dragged.
- Your last ten attempts stay in the graph, to choose, hear, copy and remove. Redraw asks before it takes them away.
- The countdown before a recording can be called off, with Record or Esc.
- Compare plays the speaker and then you. Closeness says how close your melody is.
- The graph shows the microphone's volume while you speak.
- When you leave a note, its recordings can go to Anki's trash.
- A recording you have forgotten asks after 5 minutes whether you are still using it, and ends by itself without an answer. You can change the times in Settings.

**New to set up**

- Saved settings show at once in everything that is open, also during a review.
- Shortcuts for every button, of your own choice, and one that plays from the beginning again.
- Smaller or larger text and buttons with a slider, a preview of your toolbar, and the language.
- Apply saves the settings and leaves the window open.
- The toolbar also works in the new editor that Anki 26 offers to try.
- A batch run with a preset puts the audio back where it was, unless you choose another field. If that field has content, a warning says in how many notes it would be replaced. You can turn it off.
- Triggers for edited notes leave alone what you changed with the toolbar. When a trigger converts a sound, to MP3 for example, the toolbar saves its edits in that format, too. A format you choose with Convert stays.
- The Help explains every button, your own recordings, and what is good to know.
- The settings of Anki Audio Quick Editor can also be imported later, in Settings.
