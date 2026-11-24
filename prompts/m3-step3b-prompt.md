# M3 步骤 3B：把 gui.py 接到真引擎（替换演示桩）

工作目录：`~/workspace/goals/ai-monetization-space/products/subtitle-tool/`。本轮只做这一步，不要顺手做步骤 4（验收记录、README 同步、笔记本实测）。

## 开工前必读

1. 先读 `~/workspace/goals/ai-monetization-space/files/workshop-reflections.md` 的常驻检查清单和最近一篇反思（#9），按清单要求做事。
2. 再读 `M3-PLAN.md` 第 3、5 节（步骤 3 的交付约束）、本目录的 `gui.py`、`gui_engine.py`、`subtitle_tool.py` 全文。
3. **先去 GitHub 找现成项目调用或借鉴，不要从零开始。** 形态参照仍是 ScribeDrop v0.1.0（MIT）：后台线程只发事件、Tk 用 `after` 取事件更新控件（M3-PLAN.md 第 2 节已记录源码链接）。只借鉴形态，不 fork、不抄引擎代码——引擎就是本目录已有的 `gui_engine.run_job` + `subtitle_tool.transcribe`，不要另写转写逻辑。

## 任务：只改 `gui.py`（如需为接线给 `gui_engine.py` / `subtitle_tool.py` 打小补丁，允许，但要在总结里逐条说明改了什么、为什么）

### 1. 把演示桩换成真引擎

- `start()` 改为起 `threading.Thread(target=run_job, args=(files, ...), kwargs=dict(model=..., bilingual=..., cancelled=..., events=...))`，模型取自下拉框、双语取自开关。删掉 `demo_worker` 和 `FINISHED = "演示桩：未调用真实引擎"`，窗口标题从“字幕工具（演示）”改成“字幕工具”。
- `poll()` 按 `gui_engine` 的事件协议处理 `progress` / `done` / `error` / `stopped`：进度条与阶段文字按事件更新；`done` 显示完成文案（含实际文件名与复核汇总）；`error` 显示中文报错与下一步。
- **修掉 3A 交接里指出的迟到取消问题**：现在 `poll()` 收到 `stopped` 时只要 `cancelled` 置位就盖掉完成文案。改成：只有在没收到 `done`/`error` 的情况下才显示“已取消”；如果 `done` 已到（字幕已落盘），取消不能撤销已完成的结果，保留完成文案。取消进行中（模型调用还没返回）时状态栏显示“正在取消…”，不要谎称已停。
- 关窗（`close()`）时如有任务在跑，先置取消、等线程结束再关；不要留后台线程。

### 2. 格式表与 CLI 对齐

- 从 `subtitle_tool` 导入共享的 `MEDIA_SUFFIXES`（`.mp4/.mp3/.wav/.m4a/.flac/.mkv/.mov`），`add_files` 的过滤与 `choose_files` 的文件类型列表都改用它；“跳过 N 项”的提示文案同步改成新格式表（仍说人话）。`gui.py` 里不要再手写一份格式集合。

### 3. 自测改成真引擎（xvfb 下跑通才算完成）

- `self_test()` 不再用演示桩：用真实样本跑通以下断言（都在临时目录里跑，不要改写 `samples/`）：
  - 默认设置仍是 base、双语开；空列表禁用生成；添加/移除/清空仍可用。
  - JFK 样本（`samples/jfk-opening.wav`，复制到含中文空格的临时目录，如“课程资料/第 1 课.wav”）：点生成后真跑出双语字幕，`.en-zh.srt` / `.en-zh.txt` 落在音频旁边；复核数与 CLI 直接跑同一文件一致（自测里自己调一次 CLI 再比数字，不要手写期望数字）；跑完状态栏含实际文件名与复核汇总。
  - 取消测试：生成中途点取消，界面回到可重跑状态，目录里除输入文件外无任何新文件（不留半截字幕、不留临时目录）。
  - 法拉第长片段（`samples/long-sample/faraday-candle-lecture3.wav`）：同样走 GUI 后台任务跑双语轮，复核数与 CLI 直接跑同一文件一致。
  - 取消后重跑能成功（取消不是一次性状态）。
- 真引擎跑一次要 10–30 秒，`wait_until` 的 10 秒超时要相应放宽（按阶段等事件，不要写死一个过短的总超时）；自测总耗时控制在可接受范围，两次长样本（JFK + 法拉第）是本步骤必需的，不要为省时间砍掉法拉第。
- 自测失败时打印中文原因；自测本身不要在界面里留演示文案。

## 约束

- 不要提交 git（提交由主代理完成）。
- 不要改 `M3-PLAN.md`、不要改 `README.md`、不要动 `samples/` 里的任何文件、不要碰 `models/`。
- 不要联网下载新依赖。不要改 CLI 的打印文案和退出码（3A 已保证，3B 不要破坏）。
- 复核汇总的口径与 CLI 一致（复核 X 项、提示 Y 项）。

## 最终总结里必须写

- 改了哪几个文件、每处改了什么（简述）；
- 自测结果：每条自测的命令、耗时、JFK 与法拉第的复核数对照（GUI vs CLI）；
- 你的反思要点：从 GitHub（ScribeDrop）学到了什么、哪里有 AI 味风险（文案、默认值、进度显示、取消语义）、哪里做得不好、下一步（步骤 4 验收）要注意什么。
