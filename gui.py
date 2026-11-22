"""离线字幕工具的界面演示。线程与拖放处理参考 ScribeDrop v0.1.0 的 app.py。"""

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

READY = "先添加视频或音频，再点“生成字幕”。"
FINISHED = "演示桩：未调用真实引擎"
CANCELLED = "已取消，可以重新生成。"
DROP_FALLBACK = "拖放不可用，请点“选择文件”"
MEDIA_SUFFIXES = {".mp4", ".mp3", ".wav"}


def demo_worker(files, bilingual, cancelled, events):
    """只发送进度，不读写媒体。每段演示停顿都可以被取消唤醒。"""
    stages = [("识别语言", 0), ("转写", 100)]
    if bilingual:
        stages.append(("翻译", 80))
    stages.append(("写入字幕", 0))
    units = sum(total or 1 for _, total in stages)
    try:
        for index, path in enumerate(files):
            done = index * units
            for stage, total in stages:
                for count in range(0, total + 1, 5):
                    if cancelled.is_set():
                        return
                    label = f"{stage} {count}/{total}" if total else stage
                    percent = 100 * (done + count) / (len(files) * units)
                    events.put(("progress", f"{label}　·　第 {index + 1}/{len(files)} 个　{path.name}", percent))
                    if cancelled.wait(0.10 if total else 0.35):
                        return
                done += total or 1
    except Exception:
        events.put(("error", "演示中断，请重新点击“生成字幕”。", 0))
    else:
        events.put(("done", FINISHED, 100))
    finally:
        # 即使从等待中提前返回，主线程也一定能收到结束信号。
        events.put(("stopped", "", 0))


class SubtitleWindow:
    def __init__(self, root):
        self.root = root
        self.worker = None
        self.cancelled = threading.Event()
        self.events = queue.Queue()
        root.title("字幕工具（演示）")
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
        ttk.Label(body, textvariable=self.status, width=1, anchor="w").grid(
            row=5, column=0, sticky="ew", pady=(12, 5))
        self.progress = ttk.Progressbar(body, maximum=100)
        self.progress.grid(row=6, column=0, sticky="ew")
        actions = ttk.Frame(body)
        actions.grid(row=7, column=0, sticky="e", pady=(12, 0))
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
        paths = filedialog.askopenfilenames(parent=self.root, title="选择视频或音频",
                                            filetypes=[("视频和音频", "*.mp4 *.MP4 *.mp3 *.MP3 *.wav *.WAV"),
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
            self.status.set(f"跳过 {skipped} 项。请选择本机的 MP4、MP3 或 WAV 文件。")

    def remove_files(self, rows):
        if self.worker is None:
            self.files.delete(*rows)
            self.list_changed()

    def list_changed(self):
        count = len(self.files.get_children())
        self.progress["value"] = 0
        self.status.set(f"已添加 {count} 个文件，可以生成字幕。" if count else READY)
        self.refresh_controls()

    def refresh_controls(self, _event=None):
        idle = self.worker is None
        has_files = bool(self.files.get_children())
        for button, enabled in ((self.choose, idle), (self.toggle, idle),
                                (self.clear, idle and has_files), (self.generate, idle and has_files),
                                (self.remove, idle and bool(self.files.selection())),
                                (self.cancel, not idle and not self.cancelled.is_set())):
            button.state(["!disabled"] if enabled else ["disabled"])
        self.model.configure(state="readonly" if idle else "disabled")

    def start(self):
        files = tuple(Path(row) for row in self.files.get_children())
        if not files or self.worker is not None:
            return
        self.cancelled.clear()
        self.progress["value"] = 0
        self.status.set("正在准备演示…")
        self.worker = threading.Thread(target=demo_worker,
                                       args=(files, self.bilingual.get(), self.cancelled, self.events))
        try:
            self.worker.start()
        except RuntimeError:
            self.worker = None
            self.status.set("演示未能启动，请重新点击“生成字幕”。")
            return
        self.refresh_controls()
        self.poll()

    def poll(self):
        while True:
            try:
                kind, message, value = self.events.get_nowait()
            except queue.Empty:
                self.root.after(40, self.poll)
                return
            if kind == "stopped":
                self.worker.join()
                self.worker = None
                if self.cancelled.is_set():
                    self.progress["value"] = 0
                    self.status.set(CANCELLED)
                self.refresh_controls()
                return
            if not self.cancelled.is_set():
                self.progress["value"] = value
                self.status.set(message)

    def cancel_run(self):
        if self.worker is not None:
            self.cancelled.set()
            self.status.set("正在取消…")
            self.refresh_controls()

    def callback_error(self, exc_type, exc_value, traceback):
        self.status.set("操作未完成，请重试。如果仍有问题，请重新打开窗口。")

    def close(self):
        if self.worker is not None:
            self.cancelled.set()
            self.worker.join()
        self.root.destroy()


def self_test(root):
    """在虚拟显示上驱动真实控件和 after 回调。"""
    import tempfile
    import time
    from types import SimpleNamespace
    from unittest.mock import patch

    root.withdraw()
    app = SubtitleWindow(root)

    def wait_until(predicate):
        deadline = time.monotonic() + 10
        while not predicate():
            if time.monotonic() > deadline:
                raise AssertionError("等待界面更新超时")
            root.update()
            time.sleep(0.005)

    try:
        with tempfile.TemporaryDirectory(prefix="课程资料 ") as directory:
            folder = Path(directory)
            first = folder / "第 1 课 English intro.MP4"
            second = folder / "习题.wav"
            for path in (first, second):
                path.touch()
            assert app.model.get() == "base" and app.bilingual.get(), "默认设置不符"
            assert app.generate.instate(["disabled"]), "空列表应禁用生成"
            with patch.object(filedialog, "askopenfilenames", return_value=(str(first),)):
                app.choose.invoke()
            dropped = SimpleNamespace(data=f"{{{first}}} {{{second}}}")
            app.on_drop(dropped)
            assert app.files.get_children() == (str(first), str(second)), "选择文件或拖放路径解析失败"
            app.files.selection_set(str(second))
            root.update()
            app.remove.invoke()
            assert app.files.get_children() == (str(first),), "移除文件失败"

            stages = []
            app.status.trace_add("write", lambda *_: stages.append(app.status.get().split("　")[0]))
            app.generate.invoke()
            wait_until(lambda: "转写 5/100" in stages)
            worker = app.worker
            app.cancel.invoke()
            wait_until(lambda: app.worker is None)
            assert not worker.is_alive() and app.status.get() == CANCELLED, "取消失败"
            assert app.generate.instate(["!disabled"]) and app.progress["value"] == 0, "取消后未复位"
            assert set(folder.iterdir()) == {first, second}, "取消后有文件残留"

            stages.clear()
            app.generate.invoke()
            wait_until(lambda: app.worker is None)
            milestones = ["识别语言", "转写 0/100", "转写 100/100", "翻译 0/80", "翻译 80/80", "写入字幕", FINISHED]
            assert [s for s in stages if s in milestones] == milestones, "双语阶段顺序有误"
            assert app.status.get() == FINISHED and app.progress["value"] == 100, "完成状态有误"
            app.toggle.invoke()
            stages.clear()
            app.generate.invoke()
            wait_until(lambda: app.worker is None)
            assert FINISHED in stages and not any(s.startswith("翻译") for s in stages), "单语演示阶段有误"
            assert set(folder.iterdir()) == {first, second}, "完成后有文件残留"
            app.clear.invoke()
            assert not app.files.get_children() and app.generate.instate(["disabled"]), "清空失败"
    finally:
        app.close()
    print("自测通过：添加、移除、清空、取消后重跑、双语与单语进度、无输出文件。")


def main():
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
    except AssertionError as error:
        print(f"自测失败：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
