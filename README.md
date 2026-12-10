<p align="center">
  <img src="app/Resources/AppIcon.png" width="160" alt="Tidy Parrot icon: a smiling blue-and-gold macaw drawn in colored pencil">
</p>

# Tidy Parrot

Tap **fn**, speak, tap **fn** again: the text is pasted into whatever field has focus, with "um"s, "uh"s and
stutters removed. Press **Esc** while recording to discard it. The pill at the top of the screen appears on the tap, with a
spinner until the mic can hear you, then a chime plays (Tink) and the timer starts. Another chime plays when the mic
closes (Morse). A tap or Esc during the spinner cancels quietly, and a mic that stays silent for 3 s (muted, or
AirPods held by another device) ends the start with an alert. If what has focus can't take text, such as a button or a Finder file list, you hear a Pop and
recording doesn't start. Apps that don't say what has focus, such as Slack or VS Code, still record. If a
dictation went nowhere, click into the field and choose **Paste Last Dictation** from the menu. The last dictation
is kept in memory only, until you quit.

After 30 minutes without a dictation, the model is unloaded to free its memory (about 570 MB), and the menu says so.
The next tap records straight away while the model loads again, which takes under a second, so after a dictation of a
few seconds you don't wait at all.

Tech terms come out spelled the way you write them ("Datadog", "PostHog", "Next.js", "useEffect") because of a
vocabulary list. See [Vocabulary](#vocabulary).

Numbers usually come out as digits ("$49.99", "3:30"). Digits read out one at a time can come out as words, so a run
of three or more is written as one number: "ticket two five one three" pastes as "ticket 2513".

macOS also acts on a plain fn tap (emoji picker, input source or Apple Dictation), and Tidy Parrot can't block that.
Set System Settings → Keyboard → **Press 🌐 key to** → **Do Nothing**.

A small menu-bar app in Swift, plus a Python helper that runs
[Cohere Transcribe 2 Nano (MLX, 8-bit)](https://huggingface.co/mlx-community/cohere-transcribe-2.0-nano-8bit) with
clean mode on, in English. This is the `transcribe2-nano` branch. `main` runs Fluid Speech Pro.

## Setup

Requires an Apple Silicon Mac on macOS 15 or later, Xcode, and Python 3.11 or later. The `python3` that comes with
macOS is 3.9, so install a newer one from [python.org](https://www.python.org/downloads/macos/) or Homebrew. Setup
uses `python3` from your PATH; to use a different Python, run `PYTHON=/path/to/python3.12 make setup`.

```bash
make setup          # Python venv + pinned model download (~570 MB, into helper/model)
make run            # builds and opens build/TidyParrot.app (make run VERBATIM=1 keeps fillers)
```

`make help` lists everything else (tests, lint, format). The model is pinned to a revision checked against the
`mlx-audio` commit in `helper/requirements.txt`, and loaded from `helper/model` with no network access at runtime.
To update, bump `MODEL_REVISION` in `scripts/setup.sh` and the `mlx-audio` commit together, then run
`make integration`.

To run this branch next to `main`, give it its own worktree, for example
`git worktree add ../tidy-parrot-nano transcribe2-nano`, and run `make setup` there. Each checkout has its own
`helper/.venv` and `helper/model`. Don't switch one checkout between the branches: the other model's packages and
weights stay behind. Both apps read the same vocabulary file, and `make run` quits whichever one is running.

The build writes the helper's absolute paths into the app, so rebuild after moving this folder.

On first launch macOS asks for two permissions:

- **Microphone:** to record between your fn taps. If it's off, the menu says so when you tap fn.
- **Accessibility:** to see the hotkey and paste. Turn on Tidy Parrot under System Settings → Privacy & Security →
  Accessibility. The app checks every second and starts the hotkey once it's allowed. This hasn't been tested yet;
  if the hotkey doesn't work, quit and reopen the app.

### Signing

macOS ties the Accessibility grant to the app's signature. Without a certificate the build is signed ad hoc, and an
ad-hoc signature changes with every build, so **each rebuild loses the grant**. Turning the switch off and on doesn't
help, because the list entry still points at the old build. To keep the grant, create a signing certificate once:

1. Open Keychain Access, then Keychain Access → Certificate Assistant → Create a Certificate…
2. Name it `Tidy Parrot Dev`, with Identity Type **Self-Signed Root** and Certificate Type **Code Signing**.
3. Double-click the new certificate, open **Trust**, and set **Code Signing** to **Always Trust**.
4. Run `make run`. The build no longer prints the ad-hoc warning.
5. One last time, remove Tidy Parrot from the Accessibility list with "−" and add it again. Later builds keep the grant.

To use a different certificate, such as an Apple Development one, run `make run SIGN_IDENTITY="its name"`.

## Vocabulary

Choose **Edit Vocabulary** in the menu to open `~/Library/Application Support/TidyParrot/vocabulary.txt`. It holds
one term per line, spelled and capitalised the way you want it typed. Lines starting with `#` are ignored. It starts
with about 75 front-end terms (frameworks, build tools, React hooks, services). Save it and the change applies
within a few seconds, with no restart.

The list is used in two ways:

- **Boost:** off with this model. On `main`, the decoder is nudged towards your terms when what it hears is close.
  That boost was built for Fluid Speech Pro's decoder, and Nano doesn't have one yet.
- **Respelling:** after decoding, words that spell a term once spaces, case and punctuation are ignored are joined
  and recased: "data dog" → "Datadog", "next JS" → "Next.js", "use effect" → "useEffect". Terms that are
  also everyday words ("React", "Fallow", "Cypress") are skipped here, so "we need to react quickly" stays as said.

You don't list misspellings. What the list can't fix is a term that sounds like other words, such as "Qwik" and
"quick", or "CORS" and "course".

If a save can't be used (a line with no letters or digits, or a file that isn't UTF-8), the menu bar shows ⚠️ with
the line number, and the previous list stays in effect until you fix it or the helper restarts (after 30 minutes
idle, **Restart Helper**, or a relaunch), which leaves no terms. Empty the file, or delete it, to turn the
vocabulary off. To get the default list back, quit, delete the `TidyParrot` folder, and relaunch.
Option-click the icon to see how many terms are loaded and when. The ⚠️ and these details update with your next
dictation, not the moment you save: the helper reports them alongside each transcript.

Measured with Fluid Speech Pro, synthetic voices and an earlier 154-term list, on held-out sentences: exactly right
terms went from 43% to 66% with respelling alone, and to 76% with the boost as well, with no false hits on 30 trap
sentences. Expect lower numbers with a real voice and mic. Nano hasn't been measured. The 75-term default list builds
in about 30 ms after the model loads, including after an idle unload.

## How it works

```
fn down ─► an input-only Core Audio unit starts (fresh each time), closed again unless the press is a tap
fn up   ─► pill with a spinner; chime once the mic hears real audio; it stays open until the next tap
fn tap  ─► resample to 16 kHz mono ─► helper over stdin ─► text over stdout
        ─► clipboard + ⌘V ─► your clipboard restored 0.5 s later
```

- `app/`: Swift package. `TidyParrotCore` holds the app logic: a `DictationController` running hotkey → recorder →
  engine → paste, with each step behind a small protocol. `TidyParrot` is the executable that launches it.
  Only a plain fn tap toggles: fn used with another key (fn+arrows, fn+Delete) is left alone. The mic starts opening
  on fn key-down to save the length of the tap. A press that turns out to be a shortcut closes it again without a
  sound, though macOS may briefly show its mic indicator. Bluetooth mics open only on the tap, because opening one
  switches the headset to its call profile. The unit opens only the mic, not the output device, and the chime waits
  for three buffers of real audio in a row, because AirPods send silence for about a second while their call link
  comes up. Esc discards the recording, and the focused app still gets the Esc. Recordings stop after 5 minutes in
  case the stopping tap is missed, since password fields hide key events from other apps.
- `helper/`: `tidy_parrot_helper.py` loads the model once and warms it up, then answers one clip at a time over the
  protocol in `wire_protocol.py`. If the app quits or crashes, the helper's stdin closes and it exits. The app also
  stops it after 30 minutes idle and starts it again on the next tap; the clip from that tap waits until the model is
  ready. `speech.py` is the only code that knows the model: it loads Nano with `mlx-audio` and transcribes each clip
  in English, in clean or verbatim mode. `vocabulary.py` reads and watches the vocabulary file, and `snap.py` respells
  the result. `boost_table.py` stays for the vocabulary boost, which is off with this model.

See [AGENTS.md](AGENTS.md) for the full architecture, conventions and where to add features.

Menu bar icon: a parrot, with ⚠️ beside it when something needs attention (open the menu to see what). The parrot
is the Fluent UI Emoji parrot by Microsoft, under the MIT license in `app/Resources/MenuBarIcon-LICENSE.txt`.
Option-click the icon for diagnostics: the model, helper state, model load time, the last dictation's timing and both
permissions.
Logs: `~/Library/Logs/TidyParrot.log` (timings only, never the text), or **Open Log** in the menu.

## Measured on an M4 Pro

| | |
|---|---|
| Model load and warm-up | ~0.13–0.18 s (a first load from a cold disk isn't measured) |
| Model in memory | ~570 MB |
| 2.4 s clip | 30 ms |
| 6 s clip | 51 ms |
| 48 s clip | ~290 ms |
| 5-minute clip | ~1.9 s, with MLX memory peaking at ~760 MB |

## Testing

```bash
make test                                   # Swift + Python unit tests, no model needed
make integration WAV=some.wav               # Swift engine against the real helper and model
make smoke WAV=some.wav                     # the helper alone, over the app's protocol
helper/.venv/bin/python helper/tidy_parrot_helper.py --file some.wav [--verbatim]
```

## Known limits

- Clean mode removes fillers and most repeats. In testing with synthetic voices it dropped "um", "uh" and "I I" but
  kept "we should we should". Where it drops a filler it can leave the filler's comma: "We should, uh, move"
  becomes "We should, move". On a clip of 16 near-identical sentences it also dropped one whole sentence as a repeat.
- English only. `LANGUAGE` in `helper/speech.py` sets it.
- A dictation shorter than 0.5 s pastes nothing. On a fraction of a second of near-silence, such as a quick second
  tap, Nano sometimes writes "Thank you.", so `helper/speech.py` doesn't send it such short clips.
- Only runs of three or more spoken digits become one number. "Two three weeks" and "twenty five" stay as the model
  wrote them, and counting aloud ("one two three four") becomes "1234".
- Paste uses key code 9 (V on QWERTY). Other keyboard layouts may need a different code.
- Recordings stop at 5 minutes. `mlx-audio` splits a clip longer than 35 s at its quietest moment near each 35 s
  mark and transcribes the parts one after another.
- `mlx-audio` installs from a GitHub commit, because Transcribe 2 support isn't on PyPI yet. `parakeet-mlx` stays
  pinned only for `boost_table.py`, which relies on its booster's internal state.
- The vocabulary is tested with about 150 terms. Much longer lists build more slowly and haven't been measured.

## Credits

Cohere Transcribe 2 Nano by Cohere, Apache 2.0, in the MLX conversion by mlx-community. It runs on
[mlx-audio](https://github.com/Blaizzy/mlx-audio), MIT.
