# Local subtitle generator — Milestones 1–3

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

Milestone 3 adds a small graphical window on top of the same engine: drag a
video in, pick a model, press one button, and watch the stages go by in Chinese.
No player, no subtitle editor, no queue management — one window, one job at a
time, subtitles next to the video.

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
Drag and drop in the window needs the optional `tkinterdnd2` package
(`python -m pip install tkinterdnd2`); without it the window still opens and
the "选择文件" button works.

## Graphical window (M3)

```bash
python gui.py
```

Drag one or more videos onto the window (or use "选择文件"), leave the model on
`base` and "生成双语字幕" ticked, and press "生成字幕". The window shows each
stage in Chinese ("提取音频 / 识别语言 / 转写 / 翻译 / 写入字幕") with counts,
and finishes with the file name plus the review summary, for example
"已生成双语字幕：第 1 课.en-zh.srt（复核 0 项，提示 3 项）". Subtitles are
written next to the video; rerunning a file that already has subtitles saves
the new set as `第 1 课 (1).srt` instead of overwriting. "取消" stops the job
and leaves no half-written subtitles. Non-English audio only produces the
original subtitles, with a Chinese note saying why. If the translation model is
missing, the window still delivers the original subtitles first and then says
in Chinese to re-extract the complete offline package. If the model takes a
while to load, the status line says so ("模型第一次加载比较慢，还在跑，请稍等")
instead of looking stuck. A 10-second English sample finishes in about 6 seconds
on a shared-CPU server VM from a cold start, well inside the 30-second target;
on the reference MacBook it took about 3 seconds.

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

Full acceptance results are in `samples/M2-ACCEPTANCE.md` (CLI, edge cases,
French audio, read-only output, different working directory, and a 90-second
public-domain science lecture) and `samples/M3-ACCEPTANCE.md` (graphical window:
10-second sample inside the 30-second target, Chinese/space paths, cancel
without leftovers, offline run, missing-model fallback, non-English note,
different working directory, and a real read-only directory). Measured on a
4-vCPU server VM (not a laptop): the 90-second lecture took about 14 seconds
bilingual with 453 MiB peak child RSS. Laptop timing (4-core/8 GB, no GPU) is
still untested — see the acceptance record's remaining items.

[RESEARCH.md](RESEARCH.md) records the GitHub comparison, license considerations,
implementation decision, and any execution failures. Nothing is published by this tool.
