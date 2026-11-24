# M3 步骤 3A：引擎适配层（进度回调 + GUI 后台任务 + 中文报错映射）

工作目录：`~/workspace/goals/ai-monetization-space/products/subtitle-tool/`。本轮只做这一步，不要顺手做步骤 3B（把 gui.py 接到真引擎）或步骤 4（验收记录、README 同步）。

## 开工前必读

1. 先读 `~/workspace/goals/ai-monetization-space/files/workshop-reflections.md` 的常驻检查清单和最近一篇反思（#9），按清单要求做事。
2. 再读 `M3-PLAN.md` 第 3、5 节（步骤 3 的交付约束）和本目录的 `subtitle_tool.py`、`gui.py` 全文。
3. **先去 GitHub 找现成项目调用或借鉴，不要从零开始。** 形态参照是 ScribeDrop v0.1.0（MIT）：它用单个后台线程跑转写、通过 `queue.Queue` 发进度事件、Tk 主线程用 `after` 取事件、取消用 `threading.Event` 在阶段间检查（见 M3-PLAN.md 第 2 节已记录的源码链接）。只借鉴形态与线程做法，不 fork 它的项目、不抄它的引擎代码——引擎继续复用本目录已有的 `subtitle_tool.py` / `bilingual_subtitles.py` / `translation.py`。选型涉及新依赖时优先 MIT/Apache 等可商用打包的许可证。

## 任务：只做 3A，产出两个落盘

### 3A-1：给 `subtitle_tool.py` 的 `transcribe()` 加进度回调，不改 CLI 行为

- `transcribe()` 增加可选参数 `progress=None`：一个回调 `progress(stage, done, total)`，stage 是中文阶段名（沿用已有的阶段说法：“提取音频”“识别语言”“转写”“翻译”“写入字幕”），done/total 是该阶段已完成计数（转写阶段按片段数计、翻译阶段按待译片段数计；无法精确计数时 total 可为 0、由调用方只显示阶段名）。
- 不传回调时行为与现在完全一致：同一批打印、同一退出码、同一输出文件。CLI（`main()`）不传回调，不要改 CLI 的任何打印文案和参数。
- 回调里抛出的异常要原样向上传播（供调用方区分“用户取消”和“引擎失败”），不要在 `transcribe()` 里吞掉。
- 在 `subtitle_tool.py` 顶部定义共享常量 `MEDIA_SUFFIXES = {'.mp4', '.mp3', '.wav', '.m4a', '.flac', '.mkv', '.mov'}`，CLI 的格式检查改用它（原来只认三种后缀）。放宽的依据：转写前 ffmpeg 先抽成 16 kHz 单声道 WAV，容器格式由 ffmpeg 负责；只放宽到 ffmpeg 常见容器，不放宽到无音轨的纯图片格式。`main()` 的帮助文案和报错文案同步改成新格式表（仍说人话）。
- `gui.py` 暂不改（那是 3B 的事），但把 `MEDIA_SUFFIXES` 的定义方式记下来供 3B 复用：3B 会从 `subtitle_tool.py` 导入它。

### 3A-2：新建 `gui_engine.py`，把引擎包成 GUI 后台任务

- 提供 `run_job(files, model, bilingual, cancelled, events)`：`files` 是 `Path` 列表，`model` 是模型名（默认 "base"），`bilingual` 是否双语，`cancelled` 是 `threading.Event`，`events` 是 `queue.Queue`。
- 事件协议与 `gui.py` 现有的 `demo_worker` 完全一致，`gui.py` 不用改就能接：
  - `("progress", "阶段 计数/总数　·　第 i/n 个 文件名", 0-100 之间的总进度)`；
  - 成功结束 `("done", "完成文案", 100)`，完成文案要说人话、写清实际结果，例如“已生成双语字幕：xxx.en-zh.srt（复核 0 项，提示 3 项）”，不要写“演示桩”这类假话；
  - 失败 `("error", "中文报错 + 下一步", 0)`；
  - 无论成功、失败还是取消，最后一定发 `("stopped", "", 0)`。
- 逐个文件调用 `transcribe(..., progress=回调)`，回调把引擎阶段翻译成事件；文件之间、写文件之前检查 `cancelled`，取消时立即停、不写任何字幕文件、不留临时文件（`transcribe()` 内部已用 `TemporaryDirectory`，确认取消路径上没有残留：取消发生在转写中途时，当前文件不产生任何输出文件）。
- 取消的语义要诚实：单文件转写进行中时，取消在当前阶段边界生效（不要谎称“立即中断转写”）；把这一点写进模块 docstring 和完成/取消文案的注释里。
- 报错映射成中文下一步（不要向用户裸露堆栈和英文 ONNX 遥测警告）：
  - 缺翻译模型 / 模型目录不完整 → “缺少翻译模型，请重新解压完整离线包再试。”
  - 输出目录只读 / 写不进 → “写不进字幕文件，请把视频复制到可写文件夹后重试。”
  - 抽音频失败（无音轨、文件损坏）→ “抽取音频失败，请确认文件能正常播放、并且含有音轨。”
  - 非英语且开了双语 → 不算失败：只出原文，并在完成文案里说明“识别为法语，双语目前只支持英语转中文，本次只生成原文。”（语言名用人话，不只写语言代码）
  - 找不到 ffmpeg → “找不到 ffmpeg，请安装它并将其加入 PATH。”
  - 其他未预料的失败 → 一句通用中文提示 + 建议用完整离线包重试，不贴堆栈。
- 完成文案要带复核汇总：复核 X 项、提示 Y 项（与 CLI 打印的同一口径）。为拿到这个数，`transcribe()` 需要把复核汇总返回出来：给 `transcribe()` 加可选返回值——返回一个小对象或 dict（例如 `{"review": n, "hint": m, "bilingual": True/False, "language": "en"}`），CLI 不用它时忽略即可；不要为了返回值改 CLI 的打印。
- 模型加载失败（`load_asr` 的 `UserError`）同样映射成中文下一步，不要直接把英文异常透传到界面。

## 自测（必须真跑，不许只写自述）

在 `gui_engine.py` 末尾加 `if __name__ == "__main__":` 自测入口（或独立的 `test_gui_engine.py`，二选一，选后者在文件头注明运行方法），用本机 `.venv/bin/python` 真跑：

1. 把 `samples/jfk-opening.wav` 复制到临时目录（不要改写 `samples/`），用 `run_job` 跑双语轮：断言 `.en-zh.srt` / `.en-zh.txt` 落盘、时间轴合法、复核数与 CLI 直接跑同一文件的结果一致（自测里自己调一次 CLI 的 `transcribe` 或子进程跑 CLI 再比数字，不要手写期望数字）。
2. 取消测试：`cancelled` 预先置位再跑，断言临时目录里除输入文件外没有任何新文件、且事件里出现 `stopped`。
3. 格式放宽测试：用 ffmpeg 把 JFK 样本转一份 `.m4a` 和一份 `.flac`，CLI 直接跑其中一份能出字幕（证明放宽的格式真能吃）；GUI 层面的格式表由 3B 验，这里只验 CLI。
4. 缺模型报错测试：传一个不存在的 `--translation-model` 目录（或等价方式），断言事件是 `error` 且文案含“重新解压完整离线包”。

自测全部通过才算完成。把自测命令、耗时、复核数写进最终总结。

## 约束

- 不要提交 git（提交由主代理完成）。
- 不要改 `gui.py`、不要改 `M3-PLAN.md`、不要改 `README.md`、不要动 `samples/` 里的任何文件。
- 不要联网下载新依赖；不要改模型文件；不要碰 `models/`。
- 翻译模型继续禁止隐式下载（M2 的约定不变）；识别模型保持 M1 的做法（首次使用可联网下载权重）。

## 最终总结里必须写

- 改了哪几个文件、每处改了什么（简述）；
- 自测结果：每条自测的命令、耗时、复核数对比；
- 你的反思要点：从 GitHub（ScribeDrop）学到了什么、哪里有 AI 味风险（文案、默认值、报错）、哪里做得不好、下一步（3B）要注意什么。
