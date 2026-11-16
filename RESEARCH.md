# GitHub-first research — 2026-11-16

Completed before implementation. Searched GitHub projects via web search, then
inspected each upstream README, LICENSE, latest commit, and latest release using
GitHub's public API and raw files (no account).

| Candidate | License | Activity observed | Pipeline / suitability |
| --- | --- | --- | --- |
| [Buzz](https://github.com/chidiwilliams/buzz) | [MIT](https://github.com/chidiwilliams/buzz/blob/main/LICENSE) | Latest commit `9eb089a` on 2026-11-16; release v1.4.5 on 2026-08-23 | Offline audio/video import, multiple Whisper backends including faster-whisper, TXT/SRT/VTT export. Full desktop GUI, plugins, live input, and optional remote backends exceed M1 scope. Borrow its local file → transcription → sibling text/subtitle export workflow. |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | [MIT](https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE) | Latest commit `6cb639e` on 2026-11-12; release v1.2.1 on 2025-10-31 | CTranslate2 inference, CPU INT8, optional Silero VAD, lazy timestamped segment generator. PyAV normally decodes input. Adopt this library directly as the transcription engine; explicitly extract audio with system ffmpeg to meet M1 requirements. |
| [OpenAI Whisper](https://github.com/openai/whisper) | [MIT](https://github.com/openai/whisper/blob/main/LICENSE), including weights per README | Latest commit `8609812` on 2026-08-31; release v20250625 published 2025-06-26 | ffmpeg decoding, log-Mel features, language detection and autoregressive decoding across sliding 30-second windows; CLI subtitle/text writers. Borrow the ffmpeg normalization and CLI model/language conventions; avoid its larger PyTorch runtime. |

## Decision and licensing

Use faster-whisper as an installed dependency, borrowing the documented approaches
above rather than forking a desktop application. Build a thin Python CLI around
its documented WhisperModel API, consume its segment generator, and write UTF-8
SRT/TXT. CPU INT8 gives a local baseline without GPU setup. No upstream application
source is vendored. All three evaluated projects permit commercial reuse under
MIT provided copyright/permission notices are retained when distributing copies
or substantial portions. Dependencies retain their own licenses.

None of these three application licenses is GPL. System ffmpeg is separately
licensed: builds are normally LGPL but enabling GPL components makes the build
GPL; distributing such a binary requires satisfying its corresponding license,
including source/notice obligations. This milestone invokes an existing executable
and does not bundle ffmpeg. Repackaging dependencies/binaries later needs a license
review; MIT application licensing does not override dependencies' obligations.

## Execution and smoke test

Implementation and verification completed below, including failures and fixes.

### Environment and download notes

- Python 3.12.3; faster-whisper 1.2.1 installed successfully in `.venv`.
  Full resolved versions are in `requirements-lock.txt`; `pip check` passed.
- System ffmpeg 8.1.2 is configured with `--enable-gpl`: this installed build
  carries GPL obligations if redistributed; no binary is included here.
- Initial sample URL used an incorrect Wikimedia hash path (`6/6d`) and returned
  HTTP 404. Resolved the actual original-file link from the Commons page (`d/d5`)
  and downloaded successfully. Browser rendering cannot display the Ogg binary;
  curl handles it normally. The unrelated W3C sample-directory lookup returned a
  cache miss; the Wikimedia sample was sufficient.
- Sample: first 30 seconds of JFK's 1961 inaugural address; public-domain source
  and exact reproduction commands are in `samples/README.md`. Full source was
  removed after clipping; the short WAV is retained.
- Hugging Face emitted an unauthenticated-download rate-limit advisory. No login
  or token was used; public model downloads do not require an account.
- First transcription failed after download: `open() got an unexpected keyword
  argument 'metadata_errors'`. Resolver selected PyAV 19.0.2, incompatible with
  faster-whisper 1.2.1's decoder call. Alternative: pin PyAV 16.0.1 in requirements
  and rerun using the already downloaded model.
- After pinning PyAV, the default `base` model succeeded with `HF_HUB_OFFLINE=1`,
  auto-detecting English at 98.9% and producing six cues. Initial verification
  caught an end timestamp of 30.780 s for 30.000 s audio. The CLI now bounds cue
  times by extracted audio duration and discards segments starting beyond it.
  Re-ran inference to regenerate the actual outputs with this correction.
- Text correctly recognizes the opening dignitaries and the beginning of the
  address. The abrupt 30-second cut yields a final repeated phrase, “of freedom.”
  This is retained as model output, not manually corrected; subtitle review is
  still necessary. Final timing/text validation checks sequential cue numbering,
  valid millisecond syntax, positive durations, nonoverlap, bounds within 30 s,
  expected opening phrases, and agreement between SRT and TXT.
- Additional checks: timestamp rollover (minute/hour), missing/unsupported input
  errors, CLI help, and dependency consistency. ONNX Runtime emitted a telemetry
  device-ID persistence warning; inference completed despite it.
- Final sample validation passed: six sequential, nonoverlapping cues within
  30.000 seconds, starting at 0.340 seconds; expected speech and TXT/SRT agreement.
- Converted the WAV to MP3 and an MP4 with a generated black video track in
  `/tmp`; both CLI runs succeeded offline with explicit `--language en` (five
  and six cues respectively). These disposable compatibility fixtures are not
  included in the repository.

### Commit blocked by workspace permissions

Attempted `git add` and the requested commit message
`M1: GitHub research + scaffold + core transcription working`. Both failed because
`.git` is mounted read-only: Git cannot create `.git/index.lock`. The workspace
permission profile explicitly gives read access to `.git`; approval escalation is
unavailable. Files remain intact and untracked, with no commit created. Once Git
metadata is writable, finish with:

```bash
git add .gitignore README.md RESEARCH.md requirements.txt requirements-lock.txt subtitle_tool.py samples
git commit -m "M1: GitHub research + scaffold + core transcription working"
```
