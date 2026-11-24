# M3 步骤 1 提示词（2026-11-22 工坊会话）

## 先决要求（必做）

- **先去 GitHub 找现成项目调用或借鉴，不要从零开始。**
- 开工前先读 `~/workspace/goals/ai-monetization-space/files/workshop-reflections.md` 的常驻检查清单和最近一篇反思（#8），按清单要求做事：想清楚受众是谁、文案和默认值有没有 AI 味、发现问题先记下来别假装没看见。
- 工作区：`~/workspace/goals/ai-monetization-space/products/subtitle-tool/`，计划文件是其中的 `M3-PLAN.md`（第 2 节待补结论、第 5 节步骤 1 的判据）。
- git 提交由主代理完成，你不要提交、不要改 git 配置。

## 任务：GUI 选型细化（只做决策记录，不写界面代码）

1. 克隆或读取 ScribeDrop 源码（https://github.com/DJsluxx/scribedrop，MIT）：确认它用的 GUI 框架、线程模型（后台转写怎么做到不卡界面）、PyInstaller 配置（spec 文件、打包后体积、包含哪些依赖）、requirements；它用 PyAV 解码、不捆绑 ffmpeg.exe 的具体做法。
2. 核实三项的许可证与体积，给出依据：tkinterdnd2（拖放）、PySide6（Qt LGPL）、PyAV。各写明许可证、来源链接（仓库或 PyPI 页面）、打包后大概增加的体积（查 PyPI wheel 大小或官方文档数据）。
3. 核实 M3-PLAN.md 表格里写着“须核实”的两项许可证：whisper-ui、whiscribe。
4. 基于以上证据给出三项决策，每项一句话结论 + 两三行理由 + 来源链接：
   (a) GUI 框架：选 tkinter + tkinterdnd2，还是 PySide6；
   (b) ffmpeg 路线：改走 PyAV，还是继续调系统 ffmpeg（只调用、不捆绑）；
   (c) 已有双语文件时的覆盖策略：弹窗问是否覆盖，还是按 ScribeDrop 做法生成 `(1)` 后缀。
5. 把结论追加进 `M3-PLAN.md` 第 2 节末尾，标题为 `### 步骤 1 决策记录（2026-11-22）`，一页以内。没核实的事写明“未核实”，不许猜、不许编数字。
6. 最终总结里写出自己的反思要点：从 GitHub 学到了什么、哪里有 AI 味风险、哪里做得不好。

## 约束

- 只改 `M3-PLAN.md` 一个文件；不要写界面代码；不要改其他文件；不要联网下载模型或权重。
- 联网只读公开仓库、PyPI、官方文档。
- 选型时优先 MIT/Apache 等可商用打包的许可证；PyQt6 是 GPL，禁用。
