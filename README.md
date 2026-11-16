# Local subtitle generator — Milestone 1

A small Python CLI that turns MP4, MP3, or WAV speech into UTF-8 SRT subtitles
and a plain TXT transcript next to the input. System ffmpeg extracts mono 16 kHz
audio; faster-whisper transcribes on the CPU using INT8 and voice activity detection.
No paid APIs, accounts, or cloud transcription. Media stays local. Initial package
and model downloads need internet; cached models can then run offline.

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
python subtitle_tool.py --help
```

Default model: `base`. Default language: automatic detection. Use Whisper language
codes such as `en`, `fr`, or `zh`. Models such as `tiny` trade accuracy for speed;
larger models need more memory and time. A local CTranslate2 model directory can
also be passed to `--model`.

For `video.mp4`, outputs are `video.srt` and `video.txt`. Reruns overwrite these
files. Inputs with the same stem share output filenames. Timestamps are relative
to the beginning of the media; each detected segment becomes one subtitle cue.
Temporary extracted audio is removed automatically. Missing files, ffmpeg failures,
and model errors return nonzero exit codes. Silent media may produce empty files.
Review recognition and timing before using subtitles: this milestone does not
include an editor, diarization, translation, or subtitle line-length formatting.

## Sample and verification

See `samples/README.md` for the public-domain speech source, download and clipping
commands, and smoke test results. The sample WAV, SRT, and TXT are included.
To force a cached-model run without network access:

```bash
HF_HUB_OFFLINE=1 python subtitle_tool.py samples/jfk-opening.wav
```

[RESEARCH.md](RESEARCH.md) records the GitHub comparison, license considerations,
implementation decision, and any execution failures. Nothing is published by this tool.
