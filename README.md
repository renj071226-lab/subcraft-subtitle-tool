# Local subtitle generator — Milestones 1–2

A small Python CLI that turns MP4, MP3, or WAV speech into UTF-8 SRT subtitles
and a plain TXT transcript next to the input. System ffmpeg extracts mono 16 kHz
audio; faster-whisper transcribes on the CPU using INT8 and voice activity detection.
No paid APIs, accounts, or cloud transcription. Media stays local. Initial package
and model downloads need internet; cached models can then run offline.

Milestone 2 adds optional English → Simplified Chinese bilingual subtitles:
same timestamps, English line on top and Chinese below, plus a paired TXT and a
review summary (items to re-check, e.g. over-long cues or split fallbacks).
Translation runs locally with an OPUS-MT model converted to CTranslate2 INT8 —
no key, no network at run time. Non-English audio is not translated; the CLI
says so in Chinese and only writes the original subtitles.

## Install

Use Python 3.10+ (tested with 3.12) and install system ffmpeg, for example
`sudo apt install ffmpeg` on Debian/Ubuntu or `brew install ffmpeg` on macOS.
Ensure `ffmpeg` is on PATH, then from this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export HF_HOME="$PWD/.hf-cache"
```

The CLI enforces this project's `.hf-cache` for Hugging Face model downloads,
regardless of the calling directory. `.venv` and model/cache files are gitignored.
`requirements-lock.txt` records the complete environment used for the smoke test;
use it instead of requirements.txt to reproduce those dependency versions.

## Usage

```bash
python subtitle_tool.py video.mp4
python subtitle_tool.py interview.mp3 --model small --language en
python subtitle_tool.py samples/jfk-opening.wav --model base
python subtitle_tool.py recording.wav --language auto
python subtitle_tool.py lecture.mp4 --bilingual
python subtitle_tool.py --help
```

Default model: `base`. Default language: automatic detection. Use Whisper language
codes such as `en`, `fr`, or `zh`. Models such as `tiny` trade accuracy for speed;
larger models need more memory and time. A local CTranslate2 model directory can
also be passed to `--model`.

For `video.mp4`, outputs are `video.srt` and `video.txt`. Reruns overwrite these
files. With `--bilingual` (English audio only), the CLI additionally writes
`video.en-zh.srt` and `video.en-zh.txt`; if those files already exist, it refuses
to overwrite unless you pass `--force`. Use `--translation-model <dir>` to point
at a different local translation model. Inputs with the same stem share output
filenames. Timestamps are relative to the beginning of the media; each detected
segment becomes one subtitle cue. Temporary extracted audio is removed
automatically. Missing files, ffmpeg failures, and model errors return nonzero
exit codes with a Chinese message. Silent media may produce empty files.

Review recognition and timing before using subtitles — and re-check every item
the review summary lists. The bilingual review flags cues that could not be
split reliably and cues that stay on screen too long, but it does **not** catch
every mistranslation: a fluent-looking Chinese line can still be wrong (for
example, "products" from a candle rendered as 产品, or "current" as 水流).
This tool has no editor, diarization, or subtitle line-length formatting yet.

## Models

- **Speech recognition** (M1): faster-whisper, default model `base`. First use
  downloads the weights into this project's `.hf-cache`; later runs work offline
  (`HF_HUB_OFFLINE=1` forces cached-only mode).
- **Translation** (M2): Helsinki-NLP `opus-mt-en-zh`, converted locally to
  CTranslate2 INT8 (81.68 MiB) and shipped in `models/opus-mt-en-zh-ct2-int8`
  (not in git; see `translation.py` for the source archive, SHA256, converter
  command, and offline verification). The CLI never downloads a translation
  model on its own — if the directory is missing it exits with a Chinese error
  telling you where the model should be.

## Licenses and attribution

- faster-whisper and CTranslate2 are MIT; OpenAI Whisper (the model family the
  recognizer is based on) is MIT.
- The translation weights come from the OPUS-MT native Marian package
  (`opus-2020-07-17.zip`, SHA256 in `translation.py`). Its model card says
  Apache-2.0, but the LICENSE inside the package is **CC-BY-4.0** — commercial
  use is allowed with attribution. The original LICENSE is kept inside the
  converted model directory; keep it in any distributed package.
- The system ffmpeg on the build machine is a `--enable-gpl` build. Calling an
  installed ffmpeg is different from bundling one, but bundling it into a
  product for sale needs a separate license review before M4 packaging.

## Sample and verification

See `samples/README.md` for the public-domain speech source, download and clipping
commands, and smoke test results. The sample WAV, SRT, and TXT are included.
To force a cached-model run without network access:

```bash
HF_HUB_OFFLINE=1 python subtitle_tool.py samples/jfk-opening.wav
HF_HUB_OFFLINE=1 python subtitle_tool.py samples/jfk-opening.wav --bilingual
```

Full acceptance results are in `samples/M2-ACCEPTANCE.md`, including edge cases
(leading silence, mid-sentence cut, trailing pause, repeated segment), a French
recording (auto-detected, not translated), read-only output and different working
directory checks, and a 90-second public-domain science lecture (Faraday,
*The Chemical History of a Candle*, Lecture III) run end to end in both modes.
Measured on a 4-vCPU server VM (not a laptop): the 90-second lecture took about
14 seconds bilingual with 453 MiB peak child RSS. Laptop timing (4-core/8 GB,
no GPU) is still untested — see the acceptance record's remaining items.

[RESEARCH.md](RESEARCH.md) records the GitHub comparison, license considerations,
implementation decision, and any execution failures. Nothing is published by this tool.
