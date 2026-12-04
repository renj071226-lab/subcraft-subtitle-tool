"""字幕窗口的后台任务，调用方在一个工作线程运行 run_job，Tk 用 after 读取队列。

取消在文件、阶段、转写片段和翻译批次的边界生效。正在执行的模型调用会先返回。
写回视频目录前再检查一次取消。一旦开始发布就写完整套字幕，保留先前已完成的文件。
线程与事件分工参考 https://github.com/DJsluxx/scribedrop/blob/v0.1.0/scribedrop/runner.py 。
"""

from pathlib import Path
import subprocess
import tempfile

from subtitle_tool import AsrModelError, TranslationModelError, system_tool_env, transcribe


LANGUAGES = {
    'af': '南非荷兰语', 'am': '阿姆哈拉语', 'ar': '阿拉伯语', 'as': '阿萨姆语',
    'az': '阿塞拜疆语', 'ba': '巴什基尔语', 'be': '白俄罗斯语', 'bg': '保加利亚语',
    'bn': '孟加拉语', 'bo': '藏语', 'br': '布列塔尼语', 'bs': '波斯尼亚语',
    'ca': '加泰罗尼亚语', 'cs': '捷克语', 'cy': '威尔士语', 'da': '丹麦语',
    'de': '德语', 'el': '希腊语', 'en': '英语', 'es': '西班牙语', 'et': '爱沙尼亚语',
    'eu': '巴斯克语', 'fa': '波斯语', 'fi': '芬兰语', 'fo': '法罗语', 'fr': '法语',
    'gl': '加利西亚语', 'gu': '古吉拉特语', 'ha': '豪萨语', 'haw': '夏威夷语',
    'he': '希伯来语', 'hi': '印地语', 'hr': '克罗地亚语', 'ht': '海地克里奥尔语',
    'hu': '匈牙利语', 'hy': '亚美尼亚语', 'id': '印度尼西亚语', 'is': '冰岛语',
    'it': '意大利语', 'ja': '日语', 'jw': '爪哇语', 'ka': '格鲁吉亚语',
    'kk': '哈萨克语', 'km': '高棉语', 'kn': '卡纳达语', 'ko': '韩语', 'la': '拉丁语',
    'lb': '卢森堡语', 'ln': '林加拉语', 'lo': '老挝语', 'lt': '立陶宛语',
    'lv': '拉脱维亚语', 'mg': '马尔加什语', 'mi': '毛利语', 'mk': '马其顿语',
    'ml': '马拉雅拉姆语', 'mn': '蒙古语', 'mr': '马拉地语', 'ms': '马来语',
    'mt': '马耳他语', 'my': '缅甸语', 'ne': '尼泊尔语', 'nl': '荷兰语',
    'nn': '新挪威语', 'no': '挪威语', 'oc': '奥克语', 'pa': '旁遮普语',
    'pl': '波兰语', 'ps': '普什图语', 'pt': '葡萄牙语', 'ro': '罗马尼亚语',
    'ru': '俄语', 'sa': '梵语', 'sd': '信德语', 'si': '僧伽罗语', 'sk': '斯洛伐克语',
    'sl': '斯洛文尼亚语', 'sn': '绍纳语', 'so': '索马里语', 'sq': '阿尔巴尼亚语',
    'sr': '塞尔维亚语', 'su': '巽他语', 'sv': '瑞典语', 'sw': '斯瓦希里语',
    'ta': '泰米尔语', 'te': '泰卢固语', 'tg': '塔吉克语', 'th': '泰语',
    'tk': '土库曼语', 'tl': '他加禄语', 'tr': '土耳其语', 'tt': '鞑靼语',
    'uk': '乌克兰语', 'ur': '乌尔都语', 'uz': '乌兹别克语', 'vi': '越南语',
    'yi': '意第绪语', 'yo': '约鲁巴语', 'zh': '中文', 'yue': '粤语',
}


class _Cancelled(Exception):
    pass


def _publish(media, directory, bilingual, cancelled):
    """同一轮的原文和双语共用编号。独占占位可以保护另一窗口刚写出的字幕。"""
    suffixes = ['.srt', '.txt']
    if bilingual:
        suffixes.extend(('.en-zh.srt', '.en-zh.txt'))
    number = 0
    while True:
        if cancelled.is_set():
            raise _Cancelled
        stem = f'{media.stem} ({number})' if number else media.stem
        reserved = []
        complete = False
        try:
            for suffix in suffixes:
                path = media.with_name(stem + suffix)
                try:
                    path.touch(exist_ok=False)
                except FileExistsError:
                    break
                reserved.append(path)
            else:
                if cancelled.is_set():
                    raise _Cancelled
                for suffix, target in zip(suffixes, reserved):
                    (directory / (media.stem + suffix)).replace(target)
                complete = True
                return reserved[2] if bilingual else reserved[0]
        finally:
            if not complete:
                for path in reserved:
                    path.unlink()
        number += 1


def _finished_file(path, result, requested_bilingual):
    kind = '双语' if result['bilingual'] else '原文'
    message = f'已生成{kind}字幕：{path.name}'
    if requested_bilingual and not result['bilingual']:
        language = LANGUAGES.get(result['language'], '其他语言')
        message += f'。识别为{language}，双语目前只支持英语转中文，本次只生成原文。'
    if not result['cues']:
        message += ' 没有识别到人声，字幕文件为空。'
    return message


def run_job(files, model='base', bilingual=True, cancelled=None, events=None, *, translation_model=None):
    """供 Thread(target=run_job, ...) 使用。cancelled 和 events 由窗口创建并共享。"""
    if cancelled is None or events is None:
        raise TypeError('run_job 需要窗口的取消信号和事件队列')
    stages = ['提取音频', '识别语言', '转写']
    if bilingual:
        stages.append('翻译')
    stages.append('写入字幕')
    completed = []
    reviews = hints = 0
    current_stage = None
    percent = 0

    def progress(stage, done, total):
        nonlocal percent, current_stage
        if cancelled.is_set():
            raise _Cancelled
        current_stage = stage
        label = f'{stage} {done}/{total}' if total else stage
        fraction = done / total if total else 0
        file_progress = (stages.index(stage) + fraction) / len(stages)
        # 拆句回退可能追加待译片段，进度条保持单调。
        percent = max(percent, 100 * (len(completed) + file_progress) / len(files))
        events.put(('progress', f'{label}　·　第 {len(completed) + 1}/{len(files)} 个　{media.name}', percent))

    try:
        if not files:
            events.put(('error', '请先添加视频或音频，再点“生成字幕”。', 0))
            return
        for media in files:
            if cancelled.is_set():
                raise _Cancelled
            current_stage = '写入字幕'
            with tempfile.TemporaryDirectory(dir=media.parent, prefix='.subtitle-job-') as staging:
                directory = Path(staging)
                try:
                    result = transcribe(media, model, 'auto', bilingual=bilingual, progress=progress,
                                        translation_model=translation_model, output_dir=directory)
                except TranslationModelError:
                    if not bilingual:
                        raise
                    # CLI 即使翻译失败也交付原文；GUI 补跑一轮原文再报错，不让用户等半天空手而归。
                    result = transcribe(media, model, 'auto', bilingual=False, progress=progress,
                                        translation_model=translation_model, output_dir=directory)
                    path = _publish(media, directory, result['bilingual'], cancelled)
                    events.put(('error',
                                f'缺少翻译模型，请重新解压完整离线包再试。'
                                f'已先生成原文字幕：{path.name}', 0))
                    return
                path = _publish(media, directory, result['bilingual'], cancelled)
            completed.append(_finished_file(path, result, bilingual))
            reviews += result['review']
            hints += result['hint']
        # done 只在最后一套字幕已经落盘时发。此时才收到的取消不能撤销已写好的字幕。
        events.put(('done', ' '.join(completed) + f'（复核 {reviews} 项，提示 {hints} 项）', 100))
    except _Cancelled:
        # Tk 收到 stopped 才显示“已取消”。等待模型返回期间只能说“正在取消”。
        return
    except Exception as exc:
        if isinstance(exc, TranslationModelError):
            message = '缺少翻译模型，请重新解压完整离线包再试。'
        elif isinstance(exc, AsrModelError):
            message = '无法加载识别模型，请检查模型名称或目录。首次使用请联网后重试。'
        elif isinstance(exc, FileNotFoundError) and exc.filename == 'ffmpeg':
            message = '找不到 ffmpeg，请安装它并将其加入 PATH。'
        elif isinstance(exc, subprocess.CalledProcessError):
            message = '抽取音频失败，请确认文件能正常播放、并且含有音轨。'
        elif isinstance(exc, OSError) and current_stage == '写入字幕':
            message = '写不进字幕文件，请把视频复制到可写文件夹后重试。'
        else:
            message = '字幕生成中断，请用完整离线包重试。'
        events.put(('error', message, 0))
    finally:
        events.put(('stopped', '', 0))


def _self_test():
    """运行 .venv/bin/python gui_engine.py，可在末尾指定下列用例名。"""
    import argparse
    import queue
    import re
    import shutil
    import sys
    import threading
    import time
    import wave
    from unittest.mock import patch

    root = Path(__file__).resolve().parent
    sample = root / 'samples/jfk-opening.wav'

    def job(media, *, cancel_at=None, **options):
        cancelled = threading.Event()
        if cancel_at == 'before':
            cancelled.set()

        class TestQueue(queue.Queue):
            started = False

            def put(self, event):
                super().put(event)
                if cancel_at == 'segment' and event[:2] == ('progress', f'转写　·　第 1/1 个　{media.name}'):
                    # 转写首次回调在迭代前，第二次在实际拿到第一段之后。
                    if self.started:
                        cancelled.set()
                    self.started = True

        events = TestQueue()
        thread = threading.Thread(target=run_job, args=([media],),
                                  kwargs=dict(cancelled=cancelled, events=events, **options))
        thread.start()
        thread.join()
        history = list(events.queue)
        assert history[-1] == ('stopped', '', 0), history
        if cancel_at:
            assert cancelled.is_set() and all(kind == 'progress' for kind, _, _ in history[:-1]), history
        return history

    def cli(media, *args):
        return subprocess.run([sys.executable, str(root / 'subtitle_tool.py'), str(media), *args],
                              text=True, capture_output=True, check=True).stdout

    def counts(message):
        if '无复核项' in message:
            return 0, 0
        match = re.search(r'复核 (\d+) 项，提示 (\d+) 项', message)
        assert match, message
        return tuple(map(int, match.groups()))

    def jfk(media):
        history = job(media)
        kind, message, percent = history[-2]
        assert (kind, percent) == ('done', 100), history
        steps = [(label.split('　')[0], value) for _, label, value in history[:-2]]
        assert list(dict.fromkeys(label.split()[0] for label, _ in steps)) == [
            '提取音频', '识别语言', '转写', '翻译', '写入字幕'], steps
        values = [value for _, value in steps]
        assert values == sorted(values) and all(0 <= v < 100 for v in values)
        for stage in ('转写', '翻译'):
            assert any(re.fullmatch(stage + r' ([1-9]\d*)/\1', label) for label, _ in steps), steps
        srt = media.with_suffix('.en-zh.srt')
        assert srt.name in message and media.with_suffix('.en-zh.txt').stat().st_size > 0
        with wave.open(str(media)) as wav:
            duration = round(1000 * wav.getnframes() / wav.getframerate())

        def millis(timestamp):
            assert re.fullmatch(r'\d{2,}:\d{2}:\d{2},\d{3}', timestamp), timestamp
            hour, minute, second, ms = map(int, re.split('[:,]', timestamp))
            assert minute < 60 and second < 60
            return ((hour * 60 + minute) * 60 + second) * 1000 + ms

        previous = 0
        cues = srt.read_text(encoding='utf-8').strip().split('\n\n')
        for i, block in enumerate(cues, 1):
            number, timing, english, chinese = block.splitlines()
            start, end = map(millis, timing.split(' --> '))
            assert int(number) == i and english.strip() and chinese.strip()
            assert previous <= start < end <= duration, timing
            previous = end
        gui_counts = counts(message)
        outputs = [media.with_suffix(ext) for ext in ('.srt', '.txt', '.en-zh.srt', '.en-zh.txt')]
        gui_bytes = [path.read_bytes() for path in outputs]
        cli_counts = counts(cli(media, '--bilingual', '--force'))
        assert gui_counts == cli_counts, (gui_counts, cli_counts)
        assert gui_bytes == [path.read_bytes() for path in outputs]
        return f'{len(cues)} 条字幕，GUI/CLI（复核，提示）= {gui_counts}/{cli_counts}'

    def cancellation(media, when):
        with patch.object(tempfile, 'tempdir', str(media.parent)):
            job(media, cancel_at=when)
        assert set(media.parent.iterdir()) == {media}
        return '仅剩输入文件，末事件 stopped'

    def formats(media):
        for suffix in ('.m4a', '.flac'):
            subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-i', str(media),
                            str(media.with_suffix(suffix))], check=True, env=system_tool_env())
        cli(media.with_suffix('.m4a'))
        assert all(media.with_suffix(suffix).stat().st_size for suffix in ('.flac', '.srt', '.txt'))
        return 'M4A、FLAC 转码成功，M4A 经 CLI 生成 SRT 和 TXT'

    def clean_env(media):
        import os
        from unittest.mock import patch

        assert '_internal' not in system_tool_env().get('LD_LIBRARY_PATH', '')
        assert '_internal' not in system_tool_env().get('DYLD_LIBRARY_PATH', '')
        with patch.dict(os.environ, {'LD_LIBRARY_PATH': '/tmp/包/_internal',
                                      'LD_LIBRARY_PATH_ORIG': '/usr/lib/orig',
                                      'DYLD_LIBRARY_PATH': '/tmp/包/_internal',
                                      'DYLD_LIBRARY_PATH_ORIG': ''}):
            env = system_tool_env()
            assert env['LD_LIBRARY_PATH'] == '/usr/lib/orig', env
            assert 'DYLD_LIBRARY_PATH' not in env, env
            assert 'LD_LIBRARY_PATH_ORIG' not in env and 'DYLD_LIBRARY_PATH_ORIG' not in env, env
        return '冻结版包内库路径不漏进 ffmpeg/open 等系统工具的子进程'

    def missing_model(media):
        history = job(media, translation_model=media.parent / '缺失模型')
        kind, message, _ = history[-2]
        assert kind == 'error', history
        assert message.startswith('缺少翻译模型，请重新解压完整离线包再试。'), history
        assert '已先生成原文字幕' in message and media.with_suffix('.srt').name in message, history
        assert set(media.parent.iterdir()) == {media, media.with_suffix('.srt'), media.with_suffix('.txt')}
        assert not list(media.parent.glob('*.en-zh.*'))
        return message

    def french(media):
        shutil.copyfile(root / 'samples/edge-cases/non-english-fr.wav', media)
        message = job(media)[-2]
        assert message[0] == 'done' and '识别为法语，双语目前只支持英语转中文，本次只生成原文。' in message[1]
        assert counts(message[1]) == (0, 0)
        assert set(media.parent.iterdir()) == {media, media.with_suffix('.srt'), media.with_suffix('.txt')}
        return message[1]

    def callback_error(media):
        fault = RuntimeError('调用方中止')

        def interrupt(stage, done, total):
            if stage == '翻译' and done:
                raise fault

        try:
            transcribe(media, 'base', 'auto', bilingual=True, progress=interrupt)
        except RuntimeError as exc:
            assert exc is fault
        else:
            raise AssertionError('翻译回调异常未传出')
        assert set(media.parent.iterdir()) == {media}
        return '翻译批次完成时抛出的同一异常传回调用方，未写字幕'

    def errors(media):
        import os

        with patch.dict(os.environ, PATH=''):
            assert job(media)[-2] == ('error', '找不到 ffmpeg，请安装它并将其加入 PATH。', 0)
        with patch.object(tempfile, 'TemporaryDirectory', side_effect=PermissionError):
            assert job(media)[-2] == ('error', '写不进字幕文件，请把视频复制到可写文件夹后重试。', 0)
        # 本机已有的空文件夹使识别器直接尝试本地权重。
        assert '无法加载识别模型' in job(media, model=str(media.parent))[-2][1]
        media.write_bytes(b'broken')
        assert job(media)[-2] == ('error', '抽取音频失败，请确认文件能正常播放、并且含有音轨。', 0)
        assert set(media.parent.iterdir()) == {media}
        return '缺 ffmpeg、写目录被拒、识别模型损坏、坏音频均收到中文下一步'

    cases = {'jfk': jfk, 'cancel': lambda m: cancellation(m, 'before'), 'formats': formats,
             'clean-env': clean_env, 'missing-model': missing_model, 'mid-cancel': lambda m: cancellation(m, 'segment'),
             'french': french, 'callback': callback_error, 'errors': errors}
    parser = argparse.ArgumentParser(description=_self_test.__doc__)
    parser.add_argument('case', nargs='?', default='all', choices=['all', *cases])
    selected = parser.parse_args().case
    for name, test in cases.items():
        if selected in ('all', name):
            start = time.perf_counter()
            with tempfile.TemporaryDirectory(prefix='课程资料 ') as directory:
                media = Path(directory) / '第 1 课.wav'
                shutil.copyfile(sample, media)
                result = test(media)
            print(f'{name} 通过（{time.perf_counter() - start:.3f} 秒） {result}', flush=True)


if __name__ == '__main__':
    _self_test()
