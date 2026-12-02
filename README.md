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

## 买家安装说明（解压即用，不用命令行）

> 写给从没用过命令行的人。买到的是两个压缩包，照下面三步走，
> 不用装 Python、不用注册账号、视频不上传。

**你会收到两个文件**

| 文件 | 大约多大 | 里面是什么 |
| --- | --- | --- |
| 应用包 `SubCraft-字幕工坊-应用包.zip` | 约 219 MB | 程序本身：窗口、转写和翻译引擎 |
| 模型包 `SubCraft-字幕工坊-模型包.zip` | 约 207 MB | 两个离线模型：语音识别 + 英译中 |

分开装是因为合在一起 662 MB，单个文件太大不好下载。两个包都要下，
缺一个都跑不全（缺模型时程序会先给你原文字幕，再中文告诉你缺模型）。

**三步安装**

1. 把应用包解压到一个你找得到的文件夹，比如桌面上的 `字幕工具`。
   解压后会多一个 `subtitle-tool` 文件夹，打开它，里面有程序
   `subtitle-tool`（Windows 上是 `subtitle-tool.exe`）、试手用的示例音频
   `jfk-10s.wav`，以及 `LICENSE`、`THIRD-PARTY-NOTICES.md` 几个文件。
2. 把模型包**解压到同一个文件夹里**，让 `models` 文件夹出现在
   `subtitle-tool` 程序旁边（不是里面）。解压完检查一下：
   `models/whisper-base/model.bin` 和
   `models/opus-mt-en-zh-ct2-int8/model.bin` 这两个文件都在，就对了。
   模型包里只有实文件，Windows 自带解压、macOS 双击解压都能直接用。
3. 双击 `subtitle-tool` 打开窗口。第一次打开要等几秒（模型第一次加载
   比较慢，窗口里会写“还在跑，请稍等”，不是卡死）。

**第一次试手**

窗口打开后，把程序旁边自带的 `jfk-10s.wav`（10 秒英文示例）拖进去，
点“生成字幕”，几秒钟就能在示例音频旁边看到 `.en-zh.srt` 双语字幕文件。
先跑通这个，再拖自己的网课视频。

**怎么确认这不是病毒**

- 程序没有安装器，不改系统、不索要管理员权限，解压就能删干净。
- 没签名，所以 Windows 第一次打开可能会弹 SmartScreen（“Windows 已保护
  你的电脑”）：点“更多信息”→“仍要运行”。macOS 上第一次打开如果被拦，
  去“系统设置 → 隐私与安全性”里点“仍要打开”。
- 不放心可以自己验：每个包都附 SHA-256 校验值，对得上就说明文件没被
  动过；也可以把文件传到 VirusTotal 扫一遍。
- 你的视频只在自己电脑上处理，不上传到任何服务器，也不需要登录。
  断网也能用（第一次打开之后全程离线）。

**出问题怎么办**

- 提示“缺少翻译模型”：模型包没解压对位置。按上面第 2 步重解一遍，
  确认 `models/opus-mt-en-zh-ct2-int8/model.bin` 在程序旁边。
- 提示“找不到 ffmpeg”：装一个系统 ffmpeg 并加进 PATH（开发者安装
  一节有各系统命令），或等 Windows/macOS 正式包（步骤 4）。
- 窗口打不开、闪退：用命令行模式看报错：`subtitle-tool --cli 视频文件
  --bilingual`，把报错原文发给卖家。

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

- 本产品自己的代码是 MIT 许可（见 `LICENSE`）。第三方组件的完整清单、
  版本与许可证见 `THIRD-PARTY-NOTICES.md`（随安装包一起分发）。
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
  **M4 步骤 3 更新**：安装包不捆绑 ffmpeg；但 PyAV 自带的 FFmpeg 库里有
  GPLv2+ 的 x264/x265，删不掉（见 `THIRD-PARTY-NOTICES.md` §3），已随包
  附 `GPL-2.0.txt` 与源码地址披露。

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
