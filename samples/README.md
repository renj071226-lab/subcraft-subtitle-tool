# Public-domain smoke-test sample

`jfk-opening.wav` is the first 30 seconds of John F. Kennedy's January 20,
1961 inaugural address, converted to mono 16 kHz PCM WAV.

- Source: https://commons.wikimedia.org/wiki/File:JFK_inaugural_address.ogg
- Original recording credited to the John F. Kennedy Presidential Library & Museum.
- Commons identifies it as a US federal government work in the public domain
  (17 USC 105), with the Public Domain Mark.
- Direct download: https://upload.wikimedia.org/wikipedia/commons/d/d5/JFK_inaugural_address.ogg

Reproduce from the project root:

```bash
curl -L --fail -o /tmp/jfk-inaugural.ogg \
  https://upload.wikimedia.org/wikipedia/commons/d/d5/JFK_inaugural_address.ogg
ffmpeg -nostdin -i /tmp/jfk-inaugural.ogg -t 30 -ac 1 -ar 16000 samples/jfk-opening.wav
.venv/bin/python subtitle_tool.py samples/jfk-opening.wav
```

The full downloaded source is omitted to keep the repository small. The included
SRT and TXT are the actual model outputs, without manual text corrections.

Smoke test (2026-11-16): faster-whisper 1.2.1 + PyAV 16.0.1, default `base`,
CPU INT8, automatic language detection: English (98.9%). Six cues, beginning at
00:00:00,340 and ending at 00:00:30,000. Verified cue numbering, SRT syntax,
positive nonoverlapping timestamps within the sample duration, expected speech,
and matching TXT content. The successful run used `HF_HUB_OFFLINE=1`.

Recognition is plausible, including the opening dignitaries and beginning of the
address, but the final phrase “of freedom.” repeats at the abrupt clip boundary.
This illustrates why model output needs review. No text was manually corrected.
