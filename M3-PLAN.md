# M3 计划：图形界面（拖进去，点生成）

调研日期：2026-11-21。本轮只做调研和计划，没有编写界面代码。本计划由主代理写（Codex 本轮额度已触顶，7:13 AM 后重试）。已先读工坊常驻检查清单、反思 #7；M2 收尾补强 A（译文质量检查）与 B（尾句检查改法）均已在本轮落地并验收，M2 现已完全收尾。

## 1. 为谁做、做到哪里

第一受众不变：用普通 CPU 笔记本看英语网课的大学生，和刚起步的自媒体新手。他们怕折腾、怕装环境、怕命令行。M3 的成败标准只有一条：**一个从没用过命令行的人，双击打开、拖进视频、点一下，就能在 30 秒内看到第一条双语字幕正在生成**。界面不是“把 CLI 参数画成按钮”，而是把“选模型、等进度、找输出文件”这三件事变得不用想。

M3 只做最小可用界面：单窗口、拖放文件、选模型、双语开关、点生成、看进度、拿到字幕和复核汇总。**不做**播放器、字幕编辑器、批量队列管理、录音、账号登录。Buzz 和 ScribeDrop 已经证明“一个窗口 + 拖放 + 进度条”就是这个品类的完整形态；我们的差异仍在 M2 攒下的东西：中文默认、双语对照、术语核对、复核报告说人话。

## 2. GitHub 优先：候选对比

| 候选与现成做法 | 许可证与商业打包 | 与本项目的关系 | 质量证据与风险 |
| --- | --- | --- | --- |
| **ScribeDrop**：[GitHub](https://github.com/DJsluxx/scribedrop) | **MIT**（仓库标 MIT；另附 GPLv2 文本与 THIRD-PARTY-NOTICES，系其依赖的说明文件，打包前须按其 NOTICES 复核） | **最接近的参照**：免费 Whisper GUI，拖放文件/文件夹 → faster-whisper → .txt/.srt/.vtt，全程本地；队列 + 单文件进度 + 总进度 + 取消；模型选择器（tiny/base/small/medium/large-v3，标下载体积，默认 small）；已有文件不覆盖（生成 `interview (1).srt`）；PyInstaller 打独立 exe；用 `local_files_only=True` 强制离线主张，并以本地 HTTP 服务器实测零请求验证 | 2026-09-05 创建，仅 7 次提交、2 星，非常新，只在一台机器上验证过发布包；Windows only。本轮只读了 README，**未读其源码**：用的 GUI 框架、线程模型、PyInstaller 配置须在步骤 1 核实，不能直接照抄。 |
| **Buzz**：[GitHub](https://github.com/chidiwilliams/buzz) | **MIT**（M1 已核实） | 已有完整桌面应用：翻译视图、播放、搜索、片段边界编辑。M1 结论仍成立：不 fork 它，借鉴交互形态 | 大而全，学习成本高；我们的界面要比它更小、更专。 |
| **whisper-ui**：[PyPI](https://pypi.org/project/whisper-ui/1.2.11/) | 须在步骤 1 核实许可证 | tkinter 界面，控制台 + 设置区 + 拖放填路径；是最轻的 GUI 路线参照 | 界面偏开发者向（控制台占大半窗口），不适合直接学；只借鉴“tkinter 就能跑”的可行性。 |
| **Faster-Whisper-XXL-GUI**：[作者博客介绍](https://www.blog.brightcoding.dev/2026/03/13/faster-whisper-xxl-gui-transcribe-youtube-local-files-in-seconds) | 须在步骤 1 核实许可证 | 功能最全的参照：主题、YouTube、批处理、自动依赖管理 | 功能太多，与“最小界面”方向相反；只借鉴主题/打包思路，不学功能清单。 |
| **whiscribe**：[PyPI](https://pypi.org/project/whiscribe/) | 须在步骤 1 核实许可证 | PyQt6 跨平台应用，模型目录检查 + 下载、上传/录音、导出 TXT/PDF/DOCX | 用 PyTorch 版 Whisper（比 faster-whisper 重）；只借鉴启动时检查模型目录的做法。 |

### 两个待定决策（步骤 1 定，不先猜）

1. **GUI 框架**：tkinter（标准库、打包最小；拖放需 tkinterdnd2，许可证待核实；默认外观旧，需 ttk 打磨）vs PySide6（Qt，LGPL、可商用打包；体积大，约多 100MB 级；外观现代）。注意：**不要用 PyQt6**——它是 GPL，打包进出售产品要履行 GPL 义务；Buzz 用 PyQt6 是因为它本身开源免费，我们不是。ScribeDrop 的框架选择是步骤 1 第一个要查的事实。
2. **ffmpeg 怎么办**：本机 ffmpeg 是 `--enable-gpl` 构建（M1 已记的雷）。ScribeDrop 的做法值得学：用 PyAV 解码（自带 FFmpeg 库），不捆绑 `ffmpeg.exe`，只在个别容器打不开时提示用户自行安装。步骤 1 要核实 PyAV 的许可证与体积，再决定 M3 是否改走 PyAV，还是继续调系统 ffmpeg（只调用、不捆绑）。

### 步骤 1 决策记录（2026-11-22）

**三项决定**

1. **GUI 选 tkinter/ttk + tkinterdnd2。** 学生拖进一节课，点“生成”，在同一个窗口看进度。ScribeDrop 用单个后台线程转写，通过 `queue.Queue` 发进度，Tk 主线程用 `after` 取事件、更新控件，取消用 `threading.Event` 在片段间检查。Buzz 的查看器还提供播放、时间戳编辑和译文切换，M3 的复核汇总用不到这些 Qt 控件。[ScribeDrop 窗口](https://github.com/DJsluxx/scribedrop/blob/v0.1.0/scribedrop/app.py) · [工作线程](https://github.com/DJsluxx/scribedrop/blob/v0.1.0/scribedrop/runner.py) · [Buzz 查看器](https://github.com/chidiwilliams/buzz/blob/ac3d9da57dd155c8f8fba5f40644392e38423e6f/buzz/widgets/transcription_viewer/transcription_viewer_widget.py)
2. **GUI 用 PyAV 解码，系统 ffmpeg 只做后备。** ScribeDrop 把原文件交给 faster-whisper，后者用 `av.open` 解第一条音轨并重采样。遇到解码失败才从 PATH 或 WinGet 安装目录找 ffmpeg，转成临时 16 kHz 单声道 WAV。这样常见网课视频省去安装步骤。接入时按解码样本数算时长，复验 M2 尾句边界；M4 按实际 DLL 核对许可证和对应源码。[转写入口](https://github.com/DJsluxx/scribedrop/blob/v0.1.0/scribedrop/engine.py#L206-L271) · [后备转换](https://github.com/DJsluxx/scribedrop/blob/v0.1.0/scribedrop/media.py) · [解码实现](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/faster_whisper/audio.py)
3. **已有双语文件时，GUI 自动另存为 `(1)`、`(2)`。** 学生重跑时可能已经手改过旧字幕。ScribeDrop 逐文件找空名；我们按对取号，只要 SRT 或 TXT 已存在，两份一起顺延。沿用成对暂存和冲突检查，完成时显示实际文件名，如“已保存：第 1 课 (1).en-zh.srt”。[ScribeDrop 命名](https://github.com/DJsluxx/scribedrop/blob/v0.1.0/scribedrop/paths.py#L38-L70) · [本项目成对写入](./subtitle_tool.py#L73-L107)

**依赖与体积**　以 Windows x64、CPython 3.11 为对照，MB 按十进制。wheel 下载量用于估算量级，本项目 PyInstaller 成品净增量未核实。

| 组件 | 商用分发要点 | 体积依据 |
| --- | --- | --- |
| tkinterdnd2 0.7.0 | Python 包为 MIT，随附的原生 tkdnd 用 Tcl/BSD 风格许可，分发须保留完整声明。[MIT](https://github.com/Eliav2/tkinterdnd2/blob/master/LICENSE) · [tkdnd 原文](https://github.com/petasis/tkdnd/blob/master/license.terms) | 跨平台 wheel 0.82 MB，解包合计 2.60 MB，Tcl/Tk 运行库另计。[PyPI 文件](https://pypi.org/project/tkinterdnd2/0.7.0/#files) |
| PySide6 6.12.0 | 绑定可选 LGPLv3、GPL 或商业许可。走 LGPL 时需保留声明、允许用户替换 Qt 库，并核对所用模块的许可。[Qt 官方许可](https://doc.qt.io/qtforpython-6/licenses.html) | 主包仅 0.58 MB，默认安装连同 Essentials、Addons、WebEngine、Pdf、shiboken6 共约 259.2 MB。只打包用到的控件可裁剪。[PyPI 依赖清单](https://pypi.org/pypi/PySide6/6.12.0/json) · [Essentials](https://pypi.org/project/PySide6-Essentials/6.12.0/#files) · [WebEngine](https://pypi.org/project/PySide6-WebEngine/6.12.0.140/#files) |
| PyAV 16.0.1 | 绑定为 BSD-3-Clause。实查本版 Windows wheel 的 `av.libs` 含 FFmpeg、libx264、libx265；后两者为 GPLv2+。ScribeDrop 随发布包提供 GPL 文本和对应源码。[上游分发说明](https://github.com/DJsluxx/scribedrop/releases/tag/v0.1.0) · [FFmpeg 许可](https://ffmpeg.org/legal.html) | wheel 32.30 MB，解包合计 90.31 MB。本项目已锁定该版本，改用它读原视频可复用同一份库。[PyPI 文件](https://pypi.org/project/av/16.0.1/#files) · [本项目依赖](./requirements.txt) |

**ScribeDrop v0.1.0 打包。** 仓库未提交 spec。`build_exe.bat` 以 `pyinstaller_entry.py` 为入口，用 `--onedir --windowed` 收集 tkinterdnd2、faster_whisper、ctranslate2、av 及 onnxruntime 数据，排除 NVIDIA 模块并清除残余 CUDA DLL。CPU 包随附 FFmpeg 动态库，不带 `ffmpeg.exe` 或 Whisper 权重。发布 ZIP 为 **100.46 MB**，按 ZIP 目录汇总，解包文件共 **257.96 MB**。运行要求为 `faster-whisper>=1.1,<2`、`tkinterdnd2>=0.4,<1`；开发另加 pytest≥8，可选 GPU 依赖为 cuBLAS 12 和 cuDNN 9。[构建脚本](https://github.com/DJsluxx/scribedrop/blob/v0.1.0/build_exe.bat) · [依赖文件](https://github.com/DJsluxx/scribedrop/tree/v0.1.0) · [发布物](https://github.com/DJsluxx/scribedrop/releases/tag/v0.1.0)

**候选许可证回填。** whisper-ui 1.2.11 为 MIT；whiscribe 0.3.0 的 wheel 内 LICENSE 也是 MIT，其 PyQt6 依赖另计，仅借鉴交互。表中同名的 cbro33/Faster-Whisper-XXL-GUI 仓库采用 GPLv3。[whisper-ui 版本页](https://pypi.org/project/whisper-ui/1.2.11/) · [仓库 LICENSE](https://github.com/ddegenaro/whisper-ui/blob/main/LICENSE) · [whiscribe 发布物](https://pypi.org/project/whiscribe/0.3.0/#files) · [XXL GUI 许可](https://github.com/cbro33/Faster-Whisper-XXL-GUI/blob/main/LICENSE)

## 3. 推荐路线与交付约束

- **界面只包一层薄壳**：复用现有 `subtitle_tool.py` / `bilingual_subtitles.py` / `translation.py` 当引擎，不另写转写逻辑、不 fork 任何 GUI 项目。ScribeDrop、Buzz 只作形态参照。
- **模型随包提供**：界面启动时检查包内模型目录（做法借鉴 whiscribe），缺失时中文说明“缺少模型，请重新解压完整离线包”，不静默下载、不让用户自己去找权重。模型交付方式最终由 M4 定，M3 先按“包内目录”实现。
- **转写必须在后台线程跑**：界面不能卡死；进度要像 CLI 一样分阶段报（“识别英语 / 翻译 12/80 / 写入字幕”），先给已完成计数再考虑剩余时间估计。取消后不留下假完成文件（M2 的“先写临时文件再替换”要保留）。
- **中文优先**：窗口标题、按钮、报错、复核汇总全中文；报错必须带下一步（“把视频复制到可写文件夹后重试”这类），不向用户裸露堆栈和英文 ONNX 遥测警告（M2 步骤 4 已发现该警告吓人，M3 要在界面层过滤掉）。
- **输出位置不变**：字幕写在视频旁边，`video.srt` / `video.en-zh.srt` / `.txt`，已有双语文件默认拒绝覆盖（弹窗问是否覆盖，或按 ScribeDrop 做法生成 `(1)`——步骤 1 定，二选一）。

## 4. 界面必须给人的体验（M3 开工前清单）

1. **30 秒拿到第一个成果**：双击打开 → 拖进 10 秒样本 → 点生成 → 30 秒内看到双语字幕文件已生成（模型已随包提供、普通 CPU 冷启动）。未达标就记录耗时并调整，不宣称已达成。
2. **拖放是第一入口**：窗口中央就是放文件的区域，写一句人话（“把视频拖到这里”），不要写“请选择输入文件路径”。同时保留“选择文件”按钮（有人不习惯拖放）。
3. **默认设置就是常用设置**：模型默认 base；双语默认开（英语视频才出中文，非英语只出原文并说明原因）；输出默认视频旁边。用户不改任何东西也能出货。
4. **进度看得懂**：显示当前阶段 + 已完成计数（“正在翻译 12/80”），不要只有一个转圈。长时间没动静时界面要说“还在跑，模型第一次加载比较慢”，不要让用户以为卡死了。
5. **取消是真的取消**：点取消就停，停后界面回到可再点的状态，不留半截字幕文件当成功。
6. **复核汇总一眼看完**：跑完显示“复核 X 项，提示 Y 项”，点一下打开复核报告；术语待核对、尾句待核对这类条目在界面上能看到中文原因和时间点，不用用户去翻 SRT。
7. **中文路径和空格可用**：用“课程资料/第 1 课 English intro.mp4”实测；大写扩展名、不同工作目录都要过。
8. **出错说人话**：缺模型、磁盘只读、非英语、文件损坏，各给一句中文下一步；第一次打开 30 秒内能不能拿到第一个成果是硬指标。
9. **断网也完整走通**：干净缓存、禁用网络，从本地包目录启动并生成字幕，不要求注册或 Key；“视频不离开本机”靠断网实跑支持，不靠文案。
10. **不堆功能**：窗口上只有一个主流程；设置、关于、帮助各最多一页。均匀感是 AI 味——真人产品有取舍。

## 5. 下一轮实施：四步，逐个执行

| 步骤 | 主要产出文件 | 内容与完成判据 |
| --- | --- | --- |
| 1：GUI 选型细化 | 本计划第 2 节补结论 | 读 ScribeDrop 源码（框架、线程、PyInstaller 配置、requirements）与 Buzz 的查看器实现；核实 tkinterdnd2、PySide6、PyAV 的许可证与体积；定框架、定 ffmpeg 路线、定覆盖策略（弹窗问 vs 生成 `(1)`）。输出一页决策记录，不写界面代码。 |
| 2：界面骨架 | `gui.py`（暂定名） | 单窗口：拖放区、文件列表、模型选择、双语开关、生成按钮、进度条 + 阶段文字、取消按钮。引擎先接桩（stub），界面本身可打开、可拖放、可取消。先跑通“界面不卡死”，再接真引擎。 |
| 3：接入引擎 | `gui.py` + 引擎进度回调 | 给 `subtitle_tool.py` 加进度回调（不改 CLI 行为）；后台线程跑转写 + 翻译；取消清理临时文件；报错映射成中文下一步；跑完显示复核汇总，可打开复核报告。JFK 与法拉第样本双语轮跑通，复核数与 CLI 一致。 |
| 4：验收 | 验收记录（并入 `samples/M2-ACCEPTANCE.md` 或新建 `M3-ACCEPTANCE.md`） | 10 秒样本 30 秒线、中文/空格路径、取消无残留、断网走通、缺模型中文提示、非英语说明、不同工作目录；笔记本实测（任杰 Mac）复核；README 同步 M3 用法。 |

## 6. 本轮反思与下一轮提醒

### #8 附记 · 2026-11-21 · M3 调研（主代理；Codex 额度触顶后自写）
- **判断**：ScribeDrop 是 M3 最好的参照——MIT、形态与我们几乎一样（拖放 → faster-whisper → SRT、离线、PyInstaller 独立包），而且它已经替我们想过两个硬问题：不捆绑 ffmpeg.exe（用 PyAV 解码）、离线主张用代码强制 + 实测验证。照抄它的形态、复用我们自己的引擎，是比从零画界面聪明得多的路。
- **没核实的东西**：ScribeDrop 的 GUI 框架、线程模型、PyInstaller 配置都没读源码；tkinterdnd2、PySide6、PyAV 的许可证与体积都没核实；whisper-ui、Faster-Whisper-XXL-GUI、whiscribe 的许可证也都没查。计划里凡是写“待核实”的，步骤 1 必须先核实再动手，不能凭印象选。
- **下一轮开工先看**：Codex 额度提示 7:13 AM 后重试（未注明时区），下轮开工先确认额度再派活；M3 步骤 1 先读 ScribeDrop 源码再定框架；models/ 未进 git（已 gitignore），M4 打包前必须定模型交付方式；ffmpeg 的 GPL 构建问题仍悬在 M4，步骤 1 的 PyAV 核查是解扣子的机会。
