#!/usr/bin/env python3
"""从本地音视频生成原文字幕，可选英语转中文双语字幕。"""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

MEDIA_SUFFIXES = {'.mp4', '.mp3', '.wav', '.m4a', '.flac', '.mkv', '.mov'}
MEDIA_FORMATS = 'MP4、MP3、WAV、M4A、FLAC、MKV 或 MOV'
PROJECT_DIR = Path(__file__).resolve().parent


def _resolve_cache_dir():
    """识别模型缓存目录：冻结版先看程序旁边的模型包（分包交付），再看包内自带。

    分包交付（M4 步骤 3 定）：模型包解压到程序所在目录，形成
    <程序目录>/.hf-cache/hub。外置缓存存在时用它，否则回落到包内
    .hf-cache（源码运行与旧的全捆绑包仍走这一支）。"""
    bundled = PROJECT_DIR / '.hf-cache'
    if getattr(sys, 'frozen', False):
        external = Path(sys.executable).resolve().parent / '.hf-cache'
        if (external / 'hub').is_dir():
            return external
    return bundled


CACHE_DIR = _resolve_cache_dir()
os.environ['HF_HOME'] = str(CACHE_DIR)
os.environ['HF_HUB_CACHE'] = str(CACHE_DIR / 'hub')


class UserError(Exception):
    """可以直接显示给用户的错误。"""


class AsrModelError(UserError):
    """识别模型无法加载。"""


class TranslationModelError(UserError):
    """离线翻译模型缺失或无法读取。"""


def timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f'{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}'


def _asr_model_dir():
    """模型包里的识别模型是普通目录（models/whisper-base），优先用它。

    模型包不能沿用 .hf-cache 的符号链接布局：那套布局靠 snapshots/ 里的
    符号链接指回 blobs/ 下的权重，Windows 自带解压会把符号链接解成装着
    路径文字的小文件，模型就加载不了（2026-11-27 冻结版验证时实测复现）。
    所以模型包只放实文件，程序先找这个普通目录，找不到再走 M1 的做法。

    找两处（2026-11-28 步骤 6 干净目录验收挖出）：买家按 README 解压时，
    models/ 落在程序文件夹旁边（<安装目录>/models/whisper-base）；而
    构建脚本搭台验证时是解压到程序文件夹里面（<程序目录>/models/）。
    两处都要认，否则按 README 装的人断网会直接报“无法加载识别模型”。
    """
    if getattr(sys, 'frozen', False):
        exe_dir = Path(sys.executable).resolve().parent
        for base in (exe_dir, exe_dir.parent):
            external = base / 'models' / 'whisper-base'
            if (external / 'model.bin').is_file():
                return str(external)
    bundled = PROJECT_DIR / 'models' / 'whisper-base'
    if (bundled / 'model.bin').is_file():
        return str(bundled)
    return None


def load_asr(model_name):
    from faster_whisper import WhisperModel

    # 保持 M1 的做法：首次使用可联网下载权重，之后用本地缓存离线跑。
    # 翻译模型才禁止隐式下载（见 write_bilingual），识别模型不在此列。
    # 模型包在旁边时直接用里面的普通目录，不走 HF 缓存、不下载。
    model_path = _asr_model_dir() if model_name == 'base' else None
    try:
        return WhisperModel(model_path or model_name, device='cpu', compute_type='int8',
                            download_root=str(CACHE_DIR / 'hub'))
    except (ValueError, RuntimeError, OSError):
        raise AsrModelError(
            f'无法加载识别模型 {model_name}。请检查模型名称或本地目录；'
            '首次使用需要联网下载权重。') from None


def write_original(media, segments, duration):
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
    print(f'原文已写入（{len(cues)} 条）\n{srt_path}\n{txt_path}', flush=True)
    if not cues:
        print('没有识别到人声，原文文件为空。请确认所选文件里有讲话声。', file=sys.stderr)
    return len(cues)


def check_outputs(paths, force):
    for path in paths:
        if os.path.lexists(path):
            if not force:
                raise UserError(f'已有双语文件 {path}。同名媒体共用输出名。请先移走旧字幕，或加 --force 覆盖。')
            if not path.is_file() and not path.is_symlink():
                raise UserError(f'输出位置 {path} 不是普通文件。请移开同名目录或更换媒体文件名。')


def publish_pair(paths, result, force):
    srt, txt = paths
    # One publisher per stem, including concurrent --force runs. Keep the old
    # SRT for rollback until the second rename succeeds.
    staging = srt.with_name(f'.{srt.name}.tmp')
    try:
        staging.mkdir()
    except FileExistsError:
        raise UserError(f'双语字幕暂存目录已存在：{staging}。请等其他任务结束；若上次中断，请先移走此目录再重试。') from None
    cleanup = True
    try:
        new_srt, new_txt = staging / 'new.srt', staging / 'new.txt'
        new_srt.write_text(result.srt, encoding='utf-8')
        new_txt.write_text(result.txt, encoding='utf-8')
        check_outputs(paths, force)
        old_srt = staging / 'previous.srt'
        had_srt = os.path.lexists(srt)
        if had_srt:
            shutil.copy2(srt, old_srt, follow_symlinks=False)
        new_srt.replace(srt)
        try:
            new_txt.replace(txt)
        except BaseException:
            try:
                if had_srt:
                    old_srt.replace(srt)
                else:
                    srt.unlink()
            except OSError:
                cleanup = False
                raise UserError(f'字幕写入中断，未能还原。请保留暂存目录 {staging}，检查目录权限和旧字幕再重试。') from None
            raise
    finally:
        if cleanup:
            shutil.rmtree(staging)


class _TranslationProgress:
    """按本地翻译器的批大小计数，包含拆句后追加的待译片段。"""

    def __init__(self, translator, progress):
        self.translator = translator
        self.progress = progress
        self.done = self.total = 0
        self.callback_error = None

    def report(self):
        try:
            self.progress('翻译', self.done, self.total)
        except Exception as exc:
            # 双语模块会把翻译器异常统一包装成 SubtitleError。在调用边界还原。
            self.callback_error = exc
            raise

    def translate(self, request):
        self.total += len(request)
        self.report()
        translations = []
        for start in range(0, len(request), 8):
            batch = self.translator.translate(request[start:start + 8])
            translations.extend(batch)
            self.done += len(batch)
            self.report()
        return translations


def write_bilingual(paths, rows, duration, model_dir, force, *, progress=None, before_write=None):
    from bilingual_subtitles import NOTE_TAIL, NOTE_TERM, SubtitleError, build_bilingual_subtitles
    from translation import DEFAULT_MODEL, LocalTranslator

    if model_dir is not None:
        model_dir = os.fspath(model_dir)
    if model_dir and ('://' in model_dir or model_dir.startswith(('//', '\\\\'))):
        raise UserError('--translation-model 需要本机目录。请填写离线模型解压后所在的文件夹路径。')
    path = Path(model_dir).expanduser() if model_dir else DEFAULT_MODEL
    try:
        translator = LocalTranslator(path)
    except FileNotFoundError as exc:
        raise TranslationModelError(str(exc)) from None
    except (OSError, ValueError, RuntimeError):
        raise TranslationModelError(f'无法读取翻译模型 {path}。请重新解压完整离线包再试。') from None
    if progress is not None:
        translator = _TranslationProgress(translator, progress)
    try:
        result = build_bilingual_subtitles(rows, duration * 1000, translator)
    except SubtitleError as exc:
        if progress is not None and translator.callback_error is not None:
            raise translator.callback_error from None
        raise UserError(str(exc)) from None

    # “保留英文”只算中文行本身就是占位说明的 cue（整句回退）：
    # 中文行是“（术语待核对，见英文）”或“（尾句待核对，见英文）”的
    # 才算；片段回退的 cue 仍有中文译文（术语处留英文），不能算进去，
    # 否则法拉第 15 条里会报成“9 条保留英文”，实际只有 5 条没中文。
    held = {cue.cue_id for cue in result.cues
            if NOTE_TERM in cue.chinese or NOTE_TAIL in cue.chinese}
    print(f'翻译完成，{len(result.cues) - len(held)} 条有译文，{len(held)} 条保留英文待核对。', flush=True)
    if before_write is not None:
        before_write()
    publish_pair(paths, result, force)
    print(f'双语字幕已写入（{len(result.cues)} 条）\n{paths[0]}\n{paths[1]}')
    if not result.review_items:
        print('无复核项')
        return 0, 0
    reviews = [item for item in result.review_items if item.level == '复核']
    print(f'复核 {len(reviews)} 项，提示 {len(result.review_items) - len(reviews)} 项。')
    numbers = {cue.cue_id: i for i, cue in enumerate(result.cues, 1)}
    for item in reviews:
        number = numbers.get(item.cue_id)
        label = f'字幕 {number}' if number is not None else f'原片段 {item.cue_id}（已舍弃）'
        print(f'  {label} · {item.kind}：{item.reason}')
    return len(reviews), len(result.review_items) - len(reviews)


def system_tool_env():
    """给系统工具（ffmpeg、open、xdg-open）准备的干净进程环境。

    冻结版启动器会把包内 _internal/ 追加进 LD_LIBRARY_PATH（macOS 是
    DYLD_LIBRARY_PATH），子进程继承后会先加载包里旧版的 libstdc++，
    系统 ffmpeg 再加载它自己的新版依赖就报 GLIBCXX_3.4.31/32 缺失、
    直接退出。2026-12-04 实测：ubuntu-22.04 打的包在 glibc 2.39 的
    机器上跑，ffmpeg 子进程就是这么死的，CLI 只报“抽取音频失败”。
    系统工具只用系统库，所以起子进程前把这两个变量恢复成启动器
    保存的 *_ORIG（启动器 strings 里确认有 LD_LIBRARY_PATH_ORIG），
    没有保存值就直接删掉；PATH 等其余变量原样保留。
    """
    env = dict(os.environ)
    for var in ('LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH'):
        original = env.pop(var + '_ORIG', None)
        if original:
            env[var] = original
        else:
            env.pop(var, None)
    return env


def transcribe(media: Path, model_name: str, language: str, *, bilingual=False,
               translation_model=None, force=False, progress=None, output_dir=None):
    """返回本次的语言、实际字幕类型、原文条数和复核计数。total 为 0 表示总数未知。"""
    output = media if output_dir is None else Path(output_dir) / media.name
    paths = output.with_suffix('.en-zh.srt'), output.with_suffix('.en-zh.txt')

    def report(stage, done=0, total=0):
        if progress is not None:
            progress(stage, done, total)

    report('提取音频')
    if bilingual and language == 'en':
        check_outputs(paths, force)
    with tempfile.TemporaryDirectory(prefix='subtitle-tool-') as directory:
        audio = Path(directory) / 'audio.wav'
        subprocess.run(
            ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
             '-i', str(media), '-map', '0:a:0', '-vn', '-ac', '1', '-ar', '16000',
             '-c:a', 'pcm_s16le', str(audio)],
            check=True, capture_output=True, env=system_tool_env(),
        )
        with wave.open(str(audio)) as wav:
            duration = wav.getnframes() / wav.getframerate()
        print('音频已提取，开始识别。', flush=True)
        report('识别语言')
        model = load_asr(model_name)
        if model.model.is_multilingual and language != 'auto' and language not in model.supported_languages:
            raise UserError(f'当前识别模型不支持语言代码 {language}。请检查 --language，或用 auto 自动检测。')
        segments, info = model.transcribe(
            str(audio), language=None if language == 'auto' else language,
            beam_size=5, vad_filter=True, word_timestamps=bilingual,
        )
        # 只转写一次：生成器消费后留成列表，原文和双语共用同一批片段，
        # 两份字幕的文本和时间才不会各说各话。
        report('转写')
        if progress is None:
            segments = list(segments)
        else:
            collected = []
            for segment in segments:
                collected.append(segment)
                report('转写', len(collected))
            segments = collected
            report('转写', len(segments), len(segments))
        english = language in {'auto', 'en'} and info.language == 'en'
        print(f'识别语言：{info.language}（{info.language_probability:.1%}）', flush=True)
        if bilingual and english:
            check_outputs(paths, force)
        summary = dict(language=info.language, bilingual=bilingual and english, review=0, hint=0)

        def save_original():
            report('写入字幕')
            summary['cues'] = write_original(output, segments, duration)

        # CLI 即使翻译失败也交付原文；可取消的任务到最后一个写入边界才落盘。
        if progress is None or not summary['bilingual']:
            save_original()
        if not summary['bilingual']:
            if bilingual:
                print(f'原文语言代码为 {info.language}。双语目前只支持英语转中文，本次只生成原文。')
            return summary

        rows = [{
            'id': str(index), 'text': segment.text,
            'start_ms': float(segment.start) * 1000, 'end_ms': float(segment.end) * 1000,
            'words': [{'word': word.word, 'start_ms': float(word.start) * 1000,
                       'end_ms': float(word.end) * 1000} for word in segment.words or ()],
        } for index, segment in enumerate(
            (s for s in segments if ' '.join(s.text.split()) and s.start < duration), 1)]
        print(f'英语识别完成（{len(rows)} 个片段），开始翻译。', flush=True)
        report('翻译')
        summary['review'], summary['hint'] = write_bilingual(
            paths, rows, duration, translation_model, force, progress=progress,
            before_write=save_original if progress is not None else None)
        return summary


class ChineseParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '命令参数有误。请用 --help 查看输入文件和选项的写法。\n')


def _force_utf8_stdio() -> None:
    """把标准输出/错误切到 UTF-8，避免非中文 Windows 代码页下打印中文崩溃。

    2026-12-02 GitHub Actions 实测：windows-latest（cp1252）上冻结版
    --cli --help 在 argparse 打印中文帮助时 UnicodeEncodeError 直接退出；
    PYTHONUTF8 环境变量对冻结版不生效，只能在代码里切。编不了的字符
    替换处理；GUI 冻结版无控制台（流为 None）时静默跳过。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def main() -> int:
    _force_utf8_stdio()
    parser = ChineseParser(description=__doc__)
    parser.add_argument('media', type=Path, help=f'{MEDIA_FORMATS} 文件')
    parser.add_argument('--model', default='base', help='本地识别模型名称或目录，默认 base')
    parser.add_argument('--language', default='auto', help='原文语言代码，如 en、zh，默认自动检测')
    parser.add_argument('--bilingual', action='store_true', help='为英语音视频另存英中双语字幕')
    parser.add_argument('--translation-model', metavar='目录', help='翻译模型的本地目录，默认使用离线包自带的模型')
    parser.add_argument('--force', action='store_true', help='覆盖同名双语字幕和文本')
    args = parser.parse_args()
    try:
        media = args.media.expanduser().resolve()
        if not media.is_file():
            raise UserError(f'找不到输入文件 {media}。请检查文件路径。')
        if media.suffix.lower() not in MEDIA_SUFFIXES:
            raise UserError(f'请选择 {MEDIA_FORMATS} 文件。')
        if not shutil.which('ffmpeg'):
            raise UserError('找不到 ffmpeg。请安装它并将其加入 PATH。')
        transcribe(media, args.model, args.language.lower(), bilingual=args.bilingual,
                   translation_model=args.translation_model, force=args.force)
    except UserError as exc:
        print(exc, file=sys.stderr)
        return 1
    except subprocess.CalledProcessError:
        print('抽取音频失败。请确认文件能正常播放，并且含有音轨。', file=sys.stderr)
        return 1
    except ImportError:
        print('缺少运行组件。请使用项目虚拟环境，或重新解压完整离线包。', file=sys.stderr)
        return 1
    except OSError as exc:
        print(f'无法读写文件 {exc.filename or args.media}。请检查可用空间和目录权限，然后重试。', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('已取消。需要继续时请重新运行命令。', file=sys.stderr)
        return 130
    except Exception:
        print('字幕生成中断。请确认可以播放该文件，并使用完整的离线模型包重试。', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
