#!/usr/bin/env python3
"""Generate local SRT subtitles and a plain transcript using faster-whisper."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

PROJECT_DIR = Path(__file__).resolve().parent
# Set before importing Hugging Face libraries; never download to a global cache.
CACHE_DIR = PROJECT_DIR / '.hf-cache'
os.environ['HF_HOME'] = str(CACHE_DIR)
os.environ['HF_HUB_CACHE'] = str(CACHE_DIR / 'hub')


def timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f'{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}'


def transcribe(media: Path, model_name: str, language: str) -> None:
    from faster_whisper import WhisperModel

    with tempfile.TemporaryDirectory(prefix='subtitle-tool-') as directory:
        audio = Path(directory) / 'audio.wav'
        print('Extracting mono 16 kHz audio with ffmpeg…', flush=True)
        subprocess.run(
            ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
             '-i', str(media), '-map', '0:a:0', '-vn', '-ac', '1', '-ar', '16000',
             '-c:a', 'pcm_s16le', str(audio)],
            check=True, capture_output=True, text=True,
        )
        with wave.open(str(audio)) as wav:
            duration = wav.getnframes() / wav.getframerate()
        print(f'Loading {model_name} (CPU INT8; first use downloads weights)…', flush=True)
        model = WhisperModel(model_name, device='cpu', compute_type='int8',
                             download_root=str(CACHE_DIR / 'hub'))
        segments, info = model.transcribe(
            str(audio), language=None if language == 'auto' else language,
            beam_size=5, vad_filter=True,
        )
        print(f'Language: {info.language} ({info.language_probability:.1%})', flush=True)
        # Consume the lazy generator before touching existing output files.
        cues = []
        transcript = []
        for segment in segments:
            text = ' '.join(segment.text.split())
            if not text or segment.start >= duration:
                continue
            start = timestamp(segment.start)
            end = timestamp(min(duration, max(segment.end, segment.start + 0.001)))
            cues.append(f'{len(cues) + 1}\n{start} --> {end}\n{text}\n\n')
            transcript.append(text)
        srt_path, txt_path = media.with_suffix('.srt'), media.with_suffix('.txt')
        srt_path.write_text(''.join(cues), encoding='utf-8')
        txt_path.write_text('\n'.join(transcript) + ('\n' if transcript else ''), encoding='utf-8')
        print(f'Wrote {len(cues)} cues: {srt_path}\nTranscript: {txt_path}')
        if not cues:
            print('Warning: no speech detected; output files are empty.', file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('media', type=Path, help='Input MP4, MP3, or WAV file')
    parser.add_argument('--model', default='base', help='Whisper model name or local model directory (default: base)')
    parser.add_argument('--language', default='auto', help='Language code, e.g. en, zh; default: auto-detect')
    args = parser.parse_args()
    media = args.media.expanduser().resolve()
    if not media.is_file():
        parser.error(f'Input file does not exist: {media}')
    if media.suffix.lower() not in {'.mp4', '.mp3', '.wav'}:
        parser.error('Supported input extensions: .mp4, .mp3, .wav')
    if not shutil.which('ffmpeg'):
        parser.error('ffmpeg is missing; install it and ensure it is on PATH')
    try:
        transcribe(media, args.model, args.language.lower())
    except subprocess.CalledProcessError as exc:
        print(f'Audio extraction failed: {exc.stderr.strip()}', file=sys.stderr)
        return 1
    except Exception as exc:
        print(f'Transcription failed: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
