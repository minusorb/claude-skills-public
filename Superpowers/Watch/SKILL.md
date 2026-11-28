---
name: watch
description: "Watch a YouTube, TikTok or Instagram video"
argument-hint: "<video link(s) or file> [what to look for]"
---

Watch the video(s) in `$ARGUMENTS` and answer about them (or summarise them if nothing else was asked). You see the frames and you hear the speech: the script transcribes the sound itself.

1. Run (PowerShell or Bash), with the link exactly as given:
   `python "C:/Users/ladr0k/.claude/skills/watch/watch.py" "<link>"`
   Frames follow the length (about one per 15 s, 24 to 90). Sound: platform captions when they exist, otherwise speech-to-text with faster-whisper on the CPU (any language, ~8 s for a 30 s reel, ~3 min for 20 min). Music-only or silent clips are reported as such.
   Options: `--frames N`, `--start 1:20 --end 2:40` (one part closely), `--stt` (transcribe even when captions exist, e.g. bad auto-captions), `--stt-model medium` (hard accents, noisy audio), `--no-audio`.
   Several links: run them one after another in one shell loop and collect each `summary.md`.
2. Read `summary.md` (long videos: also `transcript.txt`; the summary cuts at ~12k characters), then Read every sheet image. Read them all before answering; on-screen text (repo names, URLs, commands, prices) is often only in the frames, so zoom into a frame with `--start/--end` and more frames when it is too small.
3. Answer from what you saw and heard. Name times (`1:42`). A short summary: what it is, the key points, any names/links/commands shown. When the video points at a tool, repo or skill, search for it and give the real link.

Hearing more than words (sound effects, music, edit timing, "does the music drown the voice", "where does a whoosh go"):
`python "C:/Users/ladr0k/.claude/skills/watch/listen.py" "<link or file>"` writes `listen.md` (speech segments, music/effects-only stretches, background level under the voice, tempo, every hit/onset to 0.1 s, silent gaps, a per-second table) and `listen.png` (waveform, hits, spectrogram, speech and music bands, loudness). Read both. Use it on your own edits too, before handing a video over: cuts on hits/beats, no dead air, no music masking speech, no clipping.

Limits, said plainly when they matter:
- Which song plays is not recognised by name; lyrics in a song may come out partly.
- A private post or one behind a login fails to download. Ask the user before adding `--cookies chrome` (it borrows their browser login); never do it unasked.
- Files go to `~/.claude/watch/<video>/`; delete that folder once the user is done with the video.
