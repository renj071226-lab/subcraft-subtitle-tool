"""本地字幕工具的 Tk 窗口。线程与拖放处理参考 ScribeDrop v0.1.0 的 app.py。"""

import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from gui_engine import run_job
from subtitle_tool import MEDIA_FORMATS, MEDIA_SUFFIXES, system_tool_env

READY = "先添加视频或音频，再点“生成字幕”。"
CANCELLED = "已取消，可以重新生成。"
DROP_FALLBACK = "拖放不可用，请点“选择文件”"
# 识别模型加载时进度条不动的容忍时间；超过就告诉用户还在跑，别以为卡死了。
SLOW_STAGE_SECONDS = 5


def _open_with_default_app(path):
    """用系统默认程序打开字幕文件；没有关联程序时逐级降级。

    返回 True=默认程序打开成功，False=走了降级（文本编辑/定位文件），
    全部失败抛 OSError。2026-12-02 Mac 真机复核实测：没关联 .srt 的
    Mac 上 `open` 报 kLSApplicationNotFoundErr（-10814），旧写法用
    Popen 不查返回码、失败了窗口里毫无提示——改为 run 查返回码，
    macOS 降级用「文本编辑」打开、再不行就在访达里定位文件。"""
    if sys.platform.startswith("win"):
        os.startfile(path)
        return True
    if sys.platform == "darwin":
        if subprocess.run(["open", str(path)], env=system_tool_env()).returncode == 0:
            return True
        if subprocess.run(["open", "-a", "TextEdit", str(path)],
                          env=system_tool_env()).returncode == 0:
            return False
        subprocess.run(["open", "-R", str(path)], check=True, env=system_tool_env())
        return False
    if subprocess.run(["xdg-open", str(path)], env=system_tool_env()).returncode == 0:
        return True
    subprocess.run(["xdg-open", str(path.parent)], check=True, env=system_tool_env())
    return False


class SubtitleWindow:
    def __init__(self, root):
        self.root = root
        self.worker = None
        self.cancelled = threading.Event()
        self.events = queue.Queue()
        self.received_result = False
        self.closing = False
        self.output_files = []
        self._job_started = 0.0
        self._last_progress = (time.monotonic(), "")
        root.title("字幕工具")
        root.tk.call("::msgcat::mclocale", "zh_cn")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.report_callback_exception = self.callback_error

        body = ttk.Frame(root, padding=20)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)
        self.drop_zone = ttk.Label(body, text="把视频拖到这里", anchor="center",
                                   font="TkHeadingFont", padding=(12, 26), relief="groove")
        self.drop_zone.grid(row=0, column=0, sticky="ew")
        self.enable_drop()

        toolbar = ttk.Frame(body)
        toolbar.grid(row=1, column=0, sticky="ew", pady=(14, 6))
        self.choose = ttk.Button(toolbar, text="选择文件", command=self.choose_files)
        self.choose.pack(side="left")
        self.clear = ttk.Button(toolbar, text="清空", command=lambda: self.remove_files(self.files.get_children()))
        self.clear.pack(side="right")
        self.remove = ttk.Button(toolbar, text="移除选中", command=lambda: self.remove_files(self.files.selection()))
        self.remove.pack(side="right", padx=6)

        listing = ttk.Frame(body)
        listing.grid(row=2, column=0, sticky="nsew")
        self.files = ttk.Treeview(listing, columns=("name", "folder"), show="headings", height=6)
        self.files.heading("name", text="文件名", anchor="w")
        self.files.heading("folder", text="所在文件夹", anchor="w")
        self.files.column("name", width=270, minwidth=120)
        self.files.column("folder", width=210, minwidth=100)
        scroll = ttk.Scrollbar(listing, command=self.files.yview)
        self.files.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.files.pack(fill="both", expand=True)
        self.files.bind("<<TreeviewSelect>>", self.refresh_controls)

        options = ttk.Frame(body)
        options.grid(row=3, column=0, sticky="ew", pady=(16, 12))
        ttk.Label(options, text="识别模型").pack(side="left")
        self.model = ttk.Combobox(options, values=("tiny", "base", "small"), width=7, state="readonly")
        self.model.set("base")
        self.model.pack(side="left", padx=(8, 20))
        self.bilingual = tk.BooleanVar(root, True)
        self.toggle = ttk.Checkbutton(options, text="生成双语字幕", variable=self.bilingual)
        self.toggle.pack(side="left")

        ttk.Separator(body).grid(row=4, column=0, sticky="ew")
        self.status = tk.StringVar(root, READY)
        status_line = ttk.Label(body, textvariable=self.status, width=1, anchor="w", justify="left")
        status_line.grid(row=5, column=0, sticky="ew", pady=(12, 5))
        status_line.bind("<Configure>", lambda event: status_line.configure(wraplength=event.width))
        self.progress = ttk.Progressbar(body, maximum=100)
        self.progress.grid(row=6, column=0, sticky="ew")
        actions = ttk.Frame(body)
        actions.grid(row=7, column=0, sticky="e", pady=(12, 0))
        self.open_subtitle = ttk.Button(actions, text="打开字幕文件", command=self.open_subtitle_file)
        self.open_subtitle.pack(side="left", padx=(0, 8))
        self.cancel = ttk.Button(actions, text="取消", command=self.cancel_run)
        self.cancel.pack(side="left", padx=(0, 8))
        self.generate = ttk.Button(actions, text="生成字幕", command=self.start)
        self.generate.pack(side="left")
        root.update_idletasks()
        root.minsize(body.winfo_reqwidth(), body.winfo_reqheight())
        self.refresh_controls()

    def enable_drop(self):
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD

            # 在已有窗口加载扩展，原生库缺失时仍可沿用同一窗口。
            if hasattr(TkinterDnD, "require"):
                TkinterDnD.require(self.root)
            else:  # 旧版尚未公开 require。
                TkinterDnD._require(self.root)
            self.drop_zone.drop_target_register(DND_FILES)
            self.drop_zone.dnd_bind("<<Drop>>", self.on_drop)
        except (ImportError, OSError, RuntimeError, tk.TclError, AttributeError):
            self.drop_zone.configure(text=DROP_FALLBACK)

    def on_drop(self, event):
        if self.worker is not None:
            return "refuse_drop"
        try:
            paths = self.root.tk.splitlist(event.data)
        except tk.TclError:
            self.status.set("没能读出拖入的文件，请点“选择文件”。")
            return "refuse_drop"
        self.add_files(paths)
        return "copy"

    def choose_files(self):
        patterns = tuple(f"*{ext}" for suffix in sorted(MEDIA_SUFFIXES)
                         for ext in (suffix, suffix.upper()))
        paths = filedialog.askopenfilenames(parent=self.root, title="选择视频或音频",
                                            filetypes=[("视频和音频", patterns),
                                                       ("所有文件", "*")])
        self.add_files(paths)

    def add_files(self, paths):
        if self.worker is not None or not paths:
            return
        skipped = 0
        for entry in paths:
            path = Path(entry).absolute()
            if path.suffix.lower() not in MEDIA_SUFFIXES or not path.is_file():
                skipped += 1
            elif not self.files.exists(str(path)):
                self.files.insert("", "end", iid=str(path), values=(path.name, str(path.parent)))
        self.list_changed()
        if skipped:
            self.status.set(f"跳过 {skipped} 项。请选择本机的 {MEDIA_FORMATS} 文件。")

    def remove_files(self, rows):
        if self.worker is None:
            self.files.delete(*rows)
            self.list_changed()

    def list_changed(self):
        count = len(self.files.get_children())
        self.progress["value"] = 0
        self.output_files = []
        self.status.set(f"已添加 {count} 个文件，可以生成字幕。" if count else READY)
        self.refresh_controls()

    def refresh_controls(self, _event=None):
        idle = self.worker is None
        has_files = bool(self.files.get_children())
        can_cancel = not idle and not self.received_result and not self.cancelled.is_set()
        for button, enabled in ((self.choose, idle), (self.toggle, idle),
                                (self.clear, idle and has_files), (self.generate, idle and has_files),
                                (self.remove, idle and bool(self.files.selection())),
                                (self.open_subtitle, idle and bool(self.output_files)),
                                (self.cancel, can_cancel)):
            button.state(["!disabled"] if enabled else ["disabled"])
        self.model.configure(state="readonly" if idle else "disabled")

    def _collect_outputs(self):
        """本轮刚写出的字幕文件：按输入文件逐个找，双语优先；只认本轮开始后
        写出的文件，免得把以前跑出来的旧字幕也算进来。"""
        outputs = []
        for row in self.files.get_children():
            media = Path(row)
            for pattern in (f"{media.stem}.en-zh.srt", f"{media.stem}.srt",
                            f"{media.stem} (*).en-zh.srt", f"{media.stem} (*).srt"):
                for path in sorted(media.parent.glob(pattern)):
                    if (path.is_file() and path.stat().st_mtime >= self._job_started - 1
                            and path not in outputs):
                        outputs.append(path)
        self.output_files = outputs

    def open_subtitle_file(self):
        if not self.output_files:
            return
        path = self.output_files[0]
        try:
            if not _open_with_default_app(path):
                self.status.set("没有能直接打开字幕的程序，已换个方式帮你打开。")
        except (OSError, subprocess.SubprocessError):
            self.status.set(f"打不开字幕文件，请到「{path.parent}」里手动打开 {path.name}。")

    def start(self):
        files = tuple(Path(row) for row in self.files.get_children())
        if not files or self.worker is not None:
            return
        self.received_result = False
        self.cancelled.clear()
        self.output_files = []
        self._job_started = time.time()
        # 上一轮的 _last_progress 不能留给新任务：中途取消发生在“识别语言”
        # 阶段时，旧标签带着旧时间戳留在这里；新任务刚启动、队列还空着，
        # 久候提示会立刻用旧标签在状态行写一句错阶段的“还在跑”，还会污染
        # 自测里按阶段断言的历史（2026-12-03 冻结版 beside 布局复现）。
        self._last_progress = (time.monotonic(), "")
        self.progress["value"] = 0
        self.status.set("正在准备字幕…")
        self.worker = threading.Thread(
            target=run_job, args=(files,),
            kwargs=dict(model=self.model.get(), bilingual=self.bilingual.get(),
                        cancelled=self.cancelled, events=self.events),
        )
        try:
            self.worker.start()
        except RuntimeError:
            self.worker = None
            self.status.set("任务未能启动，请重新点击“生成字幕”。")
            return
        self.refresh_controls()
        self.poll()

    def poll(self):
        while True:
            try:
                kind, message, value = self.events.get_nowait()
            except queue.Empty:
                if (self.worker is not None and not self.received_result
                        and not self.cancelled.is_set()):
                    at, label = self._last_progress
                    if (label.startswith("识别语言")
                            and time.monotonic() - at > SLOW_STAGE_SECONDS
                            and "还在跑" not in self.status.get()):
                        self.status.set(label + "（模型第一次加载比较慢，还在跑，请稍等）")
                self.root.after(40, self.poll)
                return
            if kind == "stopped":
                self.worker.join()
                self.worker = None
                if self.closing:
                    self.root.destroy()
                    return
                if self.cancelled.is_set() and not self.received_result:
                    self.progress["value"] = 0
                    self.status.set(CANCELLED)
                self.refresh_controls()
                return
            if kind in ("done", "error"):
                self.received_result = True
                self._collect_outputs()
                self.cancel.state(["disabled"])
            elif kind != "progress" or self.cancelled.is_set() or self.received_result:
                continue
            self._last_progress = (time.monotonic(), message)
            self.progress["value"] = value
            self.status.set(message)

    def cancel_run(self):
        if self.worker is not None:
            self.cancelled.set()
            if not self.received_result:
                self.status.set("正在取消…")
            self.refresh_controls()

    def callback_error(self, exc_type, exc_value, traceback):
        self.status.set("操作未完成，请重试。如果仍有问题，请重新打开窗口。")

    def close(self):
        if self.worker is not None:
            self.closing = True
            self.cancel_run()
            return
        self.root.destroy()


def self_test(root):
    """在虚拟显示上驱动真实控件和 after 回调。"""
    import re
    import shutil
    import subprocess
    import tempfile
    import time
    from types import SimpleNamespace
    from unittest.mock import patch

    project = Path(__file__).resolve().parent
    root.withdraw()
    app = SubtitleWindow(root)
    history = []
    app.status.trace_add("write", lambda *_: history.append(app.status.get()))

    def wait_until(predicate, step):
        # 每条新状态都重新计时，慢机器可在每个模型阶段花足两分钟。
        last_event = len(history)
        deadline = time.monotonic() + 120
        while not predicate():
            if len(history) != last_event:
                last_event = len(history)
                deadline = time.monotonic() + 120
            if time.monotonic() >= deadline or app.worker is None:
                raise AssertionError(f"等候{step}时未能继续，最后状态为「{app.status.get()}」")
            root.update()
            time.sleep(0.01)

    def counts(message):
        if "无复核项" in message:
            return 0, 0
        match = re.search(r"复核 (\d+) 项，提示 (\d+) 项", message)
        assert match, f"缺少复核汇总：{message}"
        return tuple(map(int, match.groups()))

    def compare_bilingual(media):
        started = time.monotonic()
        history.clear()
        app.generate.invoke()
        wait_until(lambda: app.worker is None, "生成字幕")
        gui_time = time.monotonic() - started
        message = app.status.get()
        srt = media.with_suffix(".en-zh.srt")
        assert srt.name in message and app.progress["value"] == 100, f"完成状态有误：{message}"
        stages = [line.split("　")[0].split()[0] for line in history if "　·　" in line]
        assert list(dict.fromkeys(stages)) == ["提取音频", "识别语言", "转写", "翻译", "写入字幕"], (
            f"后台阶段有误：{stages}")
        for path in (srt, media.with_suffix(".en-zh.txt")):
            assert path.is_file(), f"字幕未写入：{path.name}"
            content = path.read_text(encoding="utf-8")
            assert re.search(r"[a-zA-Z]{2,}", content) and re.search(r"[一-鿿]", content), (
                f"{path.name} 缺少英文或中文")
        gui_counts = counts(message)

        # 同一路径直接交给 CLI，覆盖的只是此用例中已检查过的临时字幕。
        # 冻结版没有 subtitle_tool.py 脚本入口：用 --cli 让打包后的程序自己跑
        # 命令行模式（见 main），否则它会直接打开窗口、永不退出（M4 步骤 2 的坑 3）。
        started = time.monotonic()
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--cli", str(media), "--bilingual", "--force"]
        else:
            cmd = [sys.executable, str(project / "subtitle_tool.py"), str(media), "--bilingual", "--force"]
        try:
            cli = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            raise AssertionError(f"{media.name} 的 CLI 对照超时") from None
        assert cli.returncode == 0, f"CLI 生成失败：{cli.stderr.strip()}"
        cli_counts = counts(cli.stdout)
        assert gui_counts == cli_counts, f"{media.name} 的 GUI {gui_counts} 与 CLI {cli_counts} 不一致"
        print(f"{media.name} 通过，GUI {gui_time:.2f} 秒 {gui_counts}，"
              f"CLI {time.monotonic() - started:.2f} 秒 {cli_counts}（复核，提示）。", flush=True)

    # 在 Tk 读到真实终态事件前插入一次点击，稳定覆盖落盘/报错与界面刷新之间的竞态。
    next_event = app.events.get_nowait

    def cancel_before_result():
        event = next_event()
        if event[0] in ("done", "error"):
            app.cancel.invoke()
        return event

    with tempfile.TemporaryDirectory(prefix="字幕自测 ") as directory:
        folder = Path(directory) / "课程资料"
        folder.mkdir()
        first = folder / "第 1 课.wav"
        shutil.copyfile(project / "samples/jfk-opening.wav", first)
        try:
            started = time.monotonic()
            assert app.model.get() == "base" and app.bilingual.get(), "默认模型或双语开关有误"
            assert app.generate.instate(["disabled"]), "空列表应禁用生成"
            with patch.object(filedialog, "askopenfilenames", return_value=(str(first),)) as choose:
                app.choose.invoke()
            patterns = choose.call_args.kwargs["filetypes"][0][1]
            for suffix in MEDIA_SUFFIXES:
                assert f"*{suffix}" in patterns and f"*{suffix.upper()}" in patterns, f"选择框缺少 {suffix}"
            second = Path(directory) / "习题 2.M4A"
            second.touch()
            app.on_drop(SimpleNamespace(data=f"{{{first}}} {{{second}}}"))
            assert app.files.get_children() == (str(first), str(second)), "选择、拖放或重复文件过滤失败"
            app.add_files([directory])
            assert "跳过 1 项" in app.status.get() and MEDIA_FORMATS in app.status.get(), "格式提示有误"
            app.files.selection_set(str(second))
            root.update()
            app.remove.invoke()
            assert app.files.get_children() == (str(first),), "移除文件失败"
            app.clear.invoke()
            assert not app.files.get_children() and app.generate.instate(["disabled"]), "清空失败"
            print(f"默认设置、文件格式、添加/移除/清空通过，{time.monotonic() - started:.2f} 秒。", flush=True)

            app.add_files([first])
            started = time.monotonic()
            with patch.object(tempfile, "tempdir", str(folder)):
                app.generate.invoke()
                wait_until(lambda: any(s.startswith("识别语言") for s in history), "识别语言")
                worker = app.worker
                app.cancel.invoke()
                assert app.status.get() == "正在取消…" and app.generate.instate(["disabled"]), "提前报停"
                wait_until(lambda: app.worker is None, "取消")
            assert not worker.is_alive() and app.status.get() == CANCELLED, "取消未结束"
            assert app.generate.instate(["!disabled"]) and app.progress["value"] == 0, "取消后未复位"
            assert set(folder.iterdir()) == {first}, "取消后留下字幕或暂存目录"
            print(f"中途取消通过，{time.monotonic() - started:.2f} 秒，目录只剩输入文件。", flush=True)
            with patch.object(sys.modules[__name__], "SLOW_STAGE_SECONDS", 0.5):
                compare_bilingual(first)
            assert any("还在跑" in line for line in history), "模型加载久候提示未出现"
            assert app.open_subtitle.instate(["!disabled"]), "完成后应能打开字幕文件"
            with patch.object(sys.modules[__name__], "_open_with_default_app") as opener:
                app.open_subtitle.invoke()
            opener.assert_called_once_with(first.with_suffix(".en-zh.srt"))

            app.clear.invoke()
            assert app.open_subtitle.instate(["disabled"]), "清空列表后仍能打开旧字幕"
            faraday = folder / "faraday-candle-lecture3.wav"
            shutil.copyfile(project / "samples/long-sample" / faraday.name, faraday)
            app.add_files([faraday])
            with patch.object(app.events, "get_nowait", cancel_before_result):
                compare_bilingual(faraday)
            assert "正在取消…" in history, "未触发落盘后的迟到取消"

            started = time.monotonic()
            app.clear.invoke()
            app.add_files([second])  # 空音频会让真实解码器报错。
            with patch.object(app.events, "get_nowait", cancel_before_result):
                app.generate.invoke()
                wait_until(lambda: app.worker is None, "解码报错")
            assert "请确认文件能正常播放" in app.status.get(), f"解码报错缺少下一步：{app.status.get()}"
            assert app.open_subtitle.instate(["disabled"]), "报错未出字幕时仍能打开"
            print(f"迟到取消保留报错通过，{time.monotonic() - started:.2f} 秒。", flush=True)

            started = time.monotonic()
            app.clear.invoke()
            app.add_files([first])
            app.toggle.invoke()
            history.clear()
            app.generate.invoke()
            wait_until(lambda: app.worker is None, "生成原文字幕")
            numbered = first.with_name(f"{first.stem} (1).srt")
            assert numbered.is_file() and numbered.name in app.status.get(), "未显示另存的原文字幕名"
            assert not any(s.startswith("翻译") for s in history), "关闭双语后仍进入翻译阶段"
            print(f"单语开关与重名另存通过，{time.monotonic() - started:.2f} 秒。", flush=True)

            started = time.monotonic()
            history.clear()
            app.generate.invoke()
            wait_until(lambda: any(s.startswith("提取音频") for s in history), "开始提取音频")
            closing_worker = app.worker
        finally:
            app.close()
            if app.worker is not None:
                root.mainloop()  # 失败时也等模型退出，再让临时目录清理。
        assert app.cancelled.is_set() and not closing_worker.is_alive(), "关窗后任务仍在运行"
        print(f"任务中关窗通过，{time.monotonic() - started:.2f} 秒。", flush=True)
    print("字幕窗口自测通过。")


def _exit_if_frozen(code):
    """冻结版在 macOS 上活干完不退出的问题：直接结束进程。

    2026-12-02 GitHub Actions 实测：冻结版 --cli 转写完成、字幕已落盘，
    进程却挂满 900 秒超时——ctranslate2/tokenizers 的原生线程在 macOS
    冻结版里不随主线程结束。源码运行无此问题。活已干完、输出已落盘
    时强制退出是安全的；非冻结版保持正常返回。"""
    if getattr(sys, "frozen", False):
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os._exit(code if isinstance(code, int) else 0)
    return code


def main():
    # 先把标准流切到 UTF-8：非中文 Windows 代码页下打印中文会崩
    # （subtitle_tool._force_utf8_stdio 的注释里有 2026-12-02 实测记录）。
    import subtitle_tool as _st
    _st._force_utf8_stdio()
    # --cli：冻结版的命令行入口（排障与自测的 CLI 对照用）。冻结版没有
    # subtitle_tool.py 脚本可跑，--cli 让打包后的程序直接走 CLI 逻辑，
    # 不打开窗口。源码运行时同样可用。
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        import subtitle_tool
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        return _exit_if_frozen(subtitle_tool.main())
    try:
        root = tk.Tk()
        if sys.argv[1:] == ["--self-test"]:
            self_test(root)
        else:
            SubtitleWindow(root)
            root.mainloop()
    except tk.TclError:
        print("无法打开字幕窗口，请在图形桌面运行，或用虚拟显示运行自测。", file=sys.stderr)
        return 1
    except (AssertionError, OSError) as error:
        print(f"自测失败：{error}", file=sys.stderr)
        return 1
    return _exit_if_frozen(0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
