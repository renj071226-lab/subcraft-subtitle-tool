# M4 计划：打包交付（小白能装、能验、敢买）

调研日期：2026-11-25。本轮只做调研和计划，不写打包脚本、不改产品代码。本计划由主代理写（省额度模式：七天窗口 90%，2026-11-27 11:58 北京时间才重置；本轮未派 Codex）。已先读工坊常驻检查清单、反思 #11；M3 已收尾，界面最小可用且验过。

## 1. 为谁做、做到哪里

第一受众不变：用普通 CPU 笔记本看英语网课的大学生，和刚起步的自媒体新手。他们怕折腾、怕装环境、怕命令行、怕下到病毒。M4 的成败标准只有一条：**一个从没用过命令行的人，下载一个 zip、解压、双击，就能在 30 秒内看到第一条双语字幕正在生成；而且全程知道这东西不是病毒、视频没上传、出了问题知道下一步找谁**。

M4 只做交付：PyInstaller 打包、小白安装说明、模型交付方式、许可证合规包、定价与上架文案、演示视频脚本。**不做**播放器、字幕编辑器、批量队列、录音、账号登录。**不改** M2/M3 已验收的引擎与界面行为——打包只包一层壳，包坏了修包，不动引擎。

前置提醒：打包前先让任杰在 Mac 上跑一遍 GUI 真机复核（反思 #11 的遗留：原生拖放、冷启动等待、只读提示）。那三件不等人——本轮计划先写，步骤 4 跨平台构建时再等他的复核结果；若复核发现界面问题，先修界面再出包。

## 2. GitHub 优先：ScribeDrop 的打包做法（已逐行读过原文）

| 参照 | 许可证 | 借什么 | 已核实到哪一步 |
| --- | --- | --- | --- |
| **ScribeDrop** [build_exe.bat](https://github.com/DJsluxx/scribedrop/blob/v0.1.0/build_exe.bat) | MIT | 整套 PyInstaller 打包流程：`--noconfirm --onedir --windowed --name ScribeDrop --collect-all tkinterdnd2 faster_whisper ctranslate2 av --collect-data onnxruntime --exclude-module nvidia`，入口 `pyinstaller_entry.py`；事后 purge `cudnn64_*.dll` / `cublas*.dll` / `cudart64_*.dll` / `nvrtc*.dll`，并用 PowerShell 递归校验、残留一个就让构建失败；再把 `LICENSE` + `THIRD-PARTY-NOTICES.md` + `README.md` 复制进 `dist\ScribeDrop\`，让只下载 zip 的人也能看到许可文件 | 本轮已逐行读过 build_exe.bat 全文（133 行）；其注释明确写了两点：`--exclude-module nvidia` 拦不住 ctranslate2 wheel 自带的 cudnn DLL，必须事后删；PyAV 的 libx264/x265 **不能删**，删了 `import av` 直接失败，解码全灭，只能披露 |
| **ScribeDrop** [THIRD-PARTY-NOTICES.md](https://github.com/DJsluxx/scribedrop/blob/v0.1.0/THIRD-PARTY-NOTICES.md) | MIT | 许可包的结构：§1 随包组件表（版本 + 许可 + 版权人）、§2 模型（只下载、不分发）、§3 FFmpeg 专节（摊开讲 PyAV wheel 里有 GPL 的 x264/x265、为什么删不掉、源码在哪）、§4 包内其他二进制（Intel OpenMP、PyInstaller bootloader 的 GPLv2+ 例外、微软运行库）、§5/§6 tkdnd 与 tkinterdnd2 许可原文 | 本轮已全文读过（293 行）；我们的 THIRD-PARTY-NOTICES.md 照这个骨架写，内容按本项目实测重填，不照抄数字 |
| **ScribeDrop** [README](https://github.com/DJsluxx/scribedrop/tree/v0.1.0) | MIT | 面向小白的写法：SmartScreen 警告与杀毒误报摊开讲在前面（未签名的原因、点“更多信息 → 仍要运行”、用 SHA-256 自验、去 VirusTotal 扫、不信任就从源码装）；“首次使用下载一次模型、之后断网也能用”写明边界；系统要求表（最低 4GB 内存、磁盘约 1GB 应用 + 模型） | 本轮已读过相关章节；我们的安装说明照这个态度写，别只写“解压运行”四个字 |
| **PyInstaller** 官方做法 | GPLv2+ 含 bootloader 例外 | `--onedir`（启动快、杀毒误报相对少）vs `--onefile`（单文件好看、每次启动要解包、误报更多）；`--windowed` 去控制台；`--collect-all` / `--collect-data` 收依赖数据；spec 文件优于一长串命令行（可进 git、改动留痕） | 步骤 2 试打包时再定 spec 还是命令行；ScribeDrop 用命令行 + bat，我们倾向 spec 文件进仓库 |

## 3. 本轮实测：许可证与体积（数字都是本机量的，不是抄的）

### 3.1 依赖许可证（.venv 里 METADATA 原文）

| 组件 | 本轮实测版本 | 许可证 | 说明 |
| --- | --- | --- | --- |
| faster-whisper | 1.2.1 | MIT | METADATA `License: MIT` |
| ctranslate2 | 4.9.0 | MIT | METADATA `License: MIT` |
| onnxruntime | 1.32.0 | MIT | METADATA `License: MIT License` |
| av（PyAV） | 16.0.1 | BSD-3-Clause | METADATA `License-Expression: BSD-3-Clause`；但 wheel 自带的 FFmpeg 库另计，见 3.2 |
| sentencepiece | 0.2.3 | Apache-2.0 | METADATA `License-Expression: Apache-2.0` |
| huggingface_hub | 2.4.0 | Apache-2.0 | METADATA `License: Apache-2.0` |
| tokenizers | 0.23.3 | Apache-2.0 | METADATA 分类器 `Apache Software License` |
| numpy | 2.5.5 | BSD-3-Clause 等混合 | METADATA `License-Expression: BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` |
| tqdm（requirements-lock 有） | 4.70.1 | MPL-2.0 and MIT（ScribeDrop 表格所记；本轮未重验） | 步骤 3 写 THIRD-PARTY-NOTICES 时重验 |
| tkinterdnd2 | **未安装** | MIT（M3 已核实链接）；tkdnd 为 BSD 风格许可，须原文附录 | **缺口**：本轮实测 `.venv` 里没有 tkinterdnd2，`requirements.txt` / `requirements-lock.txt` 里也没有；M3 的 GUI 在本机一直是降级模式（无拖放）跑的。步骤 2 必须先把它装进依赖、锁版本、再打包 |

### 3.2 GPL 的雷：本轮在 Linux wheel 上也实测到了

- `.venv/.../site-packages/av.libs/` 里确有 `libx264-*.so.165` 与 `libx265-*.so.215`（GPLv2+）。M3 只验过 Windows wheel 的 DLL，本轮补上 Linux：**两个平台的 PyAV wheel 都有 GPL 编解码库，删不掉**（ScribeDrop 注释已验证过删了就 `import av` 失败）。
- 本机系统 ffmpeg 是 `--enable-gpl` 构建（含 `--enable-libx264` / `--enable-libx265`），与 M1 的记录一致。**结论不变：不捆绑 `ffmpeg.exe` / 系统 ffmpeg**，只靠 PyAV 解码，ffmpeg 仅作用户自备的后备。
- 合规做法（照 ScribeDrop §3 的路子）：随包附 GPLv2 文本 + THIRD-PARTY-NOTICES.md 专节说明（x264/x265 在包里、未修改、源码地址、为什么删不掉）+ 源码索取说明；并在安装说明里写一句“想要完全不含 GPL 的版本，用源码安装方式”。
- 另两处须署名：翻译模型 opus-mt-en-zh 是 CC-BY-4.0（M2 已核实：模型卡标 Apache-2.0、原生包 LICENSE 实为 CC-BY-4.0，以包内 LICENSE 为准）；Whisper 模型权重 MIT（Systran faster-whisper-* 仓库）。

### 3.3 模型体积（决定交付方式的关键数字）

| 模型 | 实测大小 | 是否随包 |
| --- | --- | --- |
| faster-whisper base（CT2 转换版，`.hf-cache/hub/blobs`） | 139 MB（单个 blob 139,000,000 字节级） | 待定，见决策 D3 |
| opus-mt-en-zh CT2 INT8（`models/opus-mt-en-zh-ct2-int8`） | 82 MB（85,647,152 字节） | 待定，见决策 D3 |
| opus-mt 原生包 + 原始 zip（`models/opus-mt-en-zh-original` / `opus-2020-07-17.zip`） | 299 MB + 276 MB | **不随包**：只是转换用的中间产物，交付前确认不进包 |
| 两模型合计 | **约 221 MB** | — |
| 参照：ScribeDrop 发布 ZIP 100.46 MB、解包 257.96 MB（**不含**模型，模型首次使用再下载） | — | 我们的应用本体（代码 + 依赖 + Python）预计同量级；若再捆 221 MB 模型，解包后约 470 MB，ZIP 约 250–300 MB |

## 4. 决策记录（步骤 1 定，不先猜的已定完）

1. **打包路线：PyInstaller `--onedir --windowed`，照 ScribeDrop 的清单来。** 入口 `gui.py`（已有 `if __name__ == "__main__"`）；收集 tkinterdnd2 / faster_whisper / ctranslate2 / av，onnxruntime 收数据，exclude nvidia，事后 purge CUDA DLL 并校验失败即停；LICENSE + THIRD-PARTY-NOTICES.md + README 复制进包。倾向写成 `subtitle-tool.spec` 进仓库（可复核、可复现），不用一长串命令行 + bat。`--onefile` 不用：启动慢、杀毒误报更多。
2. **跨平台：本机 Linux 只能产 Linux 包；Windows 与 macOS 须另找构建机。** 候选：(a) GitHub Actions 免费 runner 上跑 PyInstaller，Windows + macOS 各出一份（步骤 2 先验证最小 workflow 能不能跑通）；(b) 任杰的 Mac 本地构建 macOS 版（他本来就要做 GUI 真机复核，可顺手一起做）。Linux 包只作试打包量体积用，不作为交付主力——目标买家是 Windows / Mac 大学生。**本轮不替他选，等步骤 2 的 Actions 验证结果再定。**
3. **模型交付方式：三方案，步骤 2 量完体积再定，倾向 (a) 或 (c)。** (a) 全捆绑：两个模型都进 zip，开箱即用，符合 M3“模型随包提供、不静默下载”的约定，代价是 ZIP 约 250–300 MB，闲鱼附件 / 网盘分发都还能接受；(b) 首次运行下载：zip 只 100 MB 级（ScribeDrop 做法），但违背 M3 约定，且 Hugging Face 在国内直连不稳、新手看到下载失败只会以为软件坏了——**不倾向**；(c) 分包：应用 zip（约 100 MB）+ 模型 zip（约 150 MB 压缩后）分开发，安装说明教把模型解压到指定目录，首启检查缺模型时中文提示去哪下。步骤 2 先量 (a) 的真实 ZIP 体积与解压后大小，再拍板；拍板前不写安装说明里的下载链接。
4. **许可合规包随包走，不只放仓库。** 随包文件：本项目 LICENSE（待定我们自己的许可，见下）、THIRD-PARTY-NOTICES.md（照 ScribeDrop §1–§6 骨架、按 3.1/3.2 实测重填）、GPLv2 文本（x264/x265 用）、CC-BY-4.0 署名（opus-mt 模型）、源码索取说明、README（安装说明）。**我们自己的代码用什么许可，步骤 3 定**：倾向 MIT（与 faster-whisper、ScribeDrop 一致；买家拿到源码也能改，但我们卖的是打包好的成品 + 教程 + 答疑，不是源码本身——定价文案里要把这点讲清楚，别让买家以为买断了代码）。
5. **定价与上架：步骤 5 再定，先锁范围。** 反思 #1 的心理价位 9.9–29.9 元不变；ScribeDrop 的“没有什么可买的”提醒我们：上架文案必须先讲清“买到的是什么”（解压即用的包 + 双语字幕 + 安装说明 + 复核报告怎么用），再讲价格。演示视频脚本与上架文案都在步骤 5 写，步骤 1 不预写价格数字。**2026-12-01/02 修订（任杰拍板）**：他让助手调研市场后定价；调研结论——同类 V2sub 年卡 ¥128.8 起、灵幕 SmarterSub 永久版 Lite ¥79 / Pro ¥149，本工具功能更简（无编辑器、无授权系统），最终定买断 **¥49.9**、上架初期引流价 **¥29.9**。9.9–29.9 区间作废，步骤 5 定稿按 ¥49.9 / ¥29.9 写。
6. **M4 前要定的两件事（反思 #11 遗留），步骤 2/3 顺带定，不另开里程碑：** 片段级回退（只把术语处留英文）与复核报告窗口内入口（至少加一个“打开字幕文件”按钮，#11 已记）。若试打包发现改动大，砍进 M4 步骤 3 的收尾清单，不扩成新功能；若只是小修，顺手做掉并写进验收记录。

## 5. 下一轮实施：六步，逐个执行

| 步骤 | 主要产出文件 | 内容与完成判据 |
| --- | --- | --- |
| 1：打包调研与计划 | 本计划 M4-PLAN.md | 读 ScribeDrop 打包脚本与许可文件原文；实测依赖许可与模型体积；定打包路线、跨平台方案、模型交付选项、许可包清单。本轮已完成。 |
| 2：试打包（Linux）+ 跨平台验证 | `subtitle-tool.spec`、试打包记录 | 先把 tkinterdnd2 装进依赖并锁版本；PyInstaller `--onedir` 打出 Linux 包，xvfb 下跑 `--self-test` 与 JFK 10 秒双语轮，量 ZIP 体积与解包大小、冷启动耗时；再验证 GitHub Actions 最小 workflow（Windows + macOS runner 能否出包）。三方案模型交付在量完体积后拍板。判据：包能打开、能跑通、体积数字是量的不是估的。 |
| 3：许可包 + 安装说明 | THIRD-PARTY-NOTICES.md、LICENSE、GPLv2 文本、README 安装章节 | 按 3.1/3.2 实测重填每一项（tqdm 等锁文件里有的要逐项重验）；安装说明写给从没用过命令行的人：解压、双击、SmartScreen/杀毒误报怎么办、SHA-256 自验、缺模型怎么办、视频不上传的说明。判据：一个没看过项目的人照着说明能装上、能出第一条字幕。**✅ 2026-11-26 完成（见 §8）：许可包逐项实测落盘；瘦身只省 hf_xet 11 MB；模型交付拍板分包且已实现（外置模型回落）；冻结版自测第一次全程跑通。** |
| 4：跨平台出包 | Windows / macOS 交付包 | 按步骤 2 的结论出包；macOS 版等任杰真机复核（原生拖放、冷启动等待、只读提示）后再定稿。判据：两平台包各跑通 JFK 10 秒双语轮；复核数与 CLI 一致。 |
| 5：定价 + 上架文案 + 演示脚本 | 定价建议、上架文案、演示视频脚本 | 定价落在 9.9–29.9 区间并讲清理由；上架文案先讲“买到什么”再讲价，写清包含什么、不包含什么（不含源码买断、不含一对一无限答疑）；演示脚本 60–90 秒：拖视频 → 点生成 → 出双语字幕 → 打开复核报告。判据：文案读起来像真人卖家，不像说明书。 |
| 6：验收 | `samples/M4-ACCEPTANCE.md` | 干净机（或干净目录）解压即用、断网跑通、中文/空格路径、缺模型中文提示、非英语说明、取消无残留；README 同步 M4；成品打包进 `files/` 给任杰验货。判据：全部验收项有实测记录，不只写“已完成”。 |

## 7. 步骤 2 试打包记录（2026-11-25，本轮；省额度模式，未派 Codex）

### 7.1 构建本身：通了

- 工具：PyInstaller 6.22.3（`.venv` 里新装；构建期依赖，不进 `requirements.txt`），tkinterdnd2 0.7.0（新装，并已补进 `requirements.txt` / `requirements-lock.txt`）。
- 入口 `gui.py`，`--onedir`，收集 tkinterdnd2 / faster_whisper / ctranslate2 / av，onnxruntime 收数据，exclude nvidia；构建约 35 秒，一次成功。构建产物已沉淀为仓库里的 `subtitle-tool.spec`（命令行只作试探，spec 才是交付入口）。
- Linux 包里没有 CUDA DLL（purge 是 Windows 专属，Linux 不用操心这一条）。

### 7.2 体积：数字是量的，结论是全捆绑太重

| 形态 | 解包后 | ZIP |
| --- | --- | --- |
| 应用本体（不含模型） | 444 MB | 未量（.so 几乎不压缩，见下） |
| 含两个模型（whisper base 139 MB + opus CT2 82 MB） | 667–668 MB | **662 MB（压缩率约 1%）** |

- 大头：av.libs 81 MB、ctranslate2.libs 80 MB（其中 libctranslate2.so 单个 78 MB）、onnxruntime 69 MB、ctranslate2 67 MB、av 35 MB、numpy.libs 23 MB、tokenizers 11 MB、hf_xet 11 MB。
- **决策 D3 更新**：(a) 全捆绑 ZIP 662 MB，闲鱼附件 / 网盘分发都太重，**不再倾向**；(c) 分包（应用包 + 模型包分开发）成为首选，步骤 3 先做瘦身（onnxruntime 的 CUDA provider、hf_xet 这类用不上的能不能裁）再拍板最终形态；(b) 首次运行下载仍不倾向（M3 约定 + 国内 HF 直连不稳）。
- 附带教训：`/tmp` 是 512 MB tmpfs，668 MB 的包打 ZIP 直接报“No space left on device”——打包产物体积测量不要放 `/tmp`。

### 7.3 冻结版跑通了，但挖出三个坑

- **跑通的部分**：冻结版双语管线端到端通过——jfk-10s 10 秒样本 2 条、复核 0 提示 1、用时 9.76 秒（含模型加载）；冻结版 GUI 双语轮 30 秒 JFK 样本 5 条中英成对，内容与 M1/M2 的记录一致；冻结版窗口在 xvfb 下能打开（15 秒超时仍在运行）。
- **坑 1：glossary.json 必须进包。** 它是运行期数据文件（`bilingual_subtitles.py` 用 `Path(__file__).with_name("glossary.json")` 读它），PyInstaller 不收非 .py 文件。漏了它，翻译完成后在写双语字幕那步报“打不开术语表”，GUI 只显示一句“字幕生成中断”——报错把真因吞了。已补进 spec 的 datas。
- **坑 2：`--add-data` 的目标别写 `_internal` 前缀。** onedir 模式下 PyInstaller 会在目标前再加一层 `_internal`，写了就落到 `_internal/_internal/` 里，程序找不到。正确写法是目标写 `models/...`，它自动落到 `_internal/models/...`。spec 已按正确写法写好并验证过落点。
- **坑 3：自测的 CLI 对照在冻结版会挂起。** `gui.py` 自测最后一步用 `sys.executable + subtitle_tool.py` 跑 CLI 对照；冻结版里 `sys.executable` 是打包后的 exe，没有 CLI 入口，未知参数直接打开 GUI 窗口、永不退出，`subprocess.run(timeout=300)` 干等到超时。本轮自测跑满 280 秒外层超时被杀，GUI 双语轮本身其实已出货（5 条 .en-zh.srt/.txt 都已落盘）。**步骤 3 必须修**：二选一——(a) 自测在 `sys.frozen` 时跳过 CLI 对照；(b) 给冻结版加 `--cli` 入口，让对照能跑。倾向 (b)，因为冻结版有个 CLI 入口对排障也有用。
- 路径解析本身没问题：冻结版里 `sys._MEIPASS` 就是 `_internal`，`DEFAULT_MODEL` 正确解析到 `_internal/models/...`，不需要改代码认路径。

### 7.4 步骤 2 未完成的部分

- GitHub Actions 跨平台验证（Windows + macOS runner 能否出包）本轮没做，留待下轮：要先有仓库与最小 workflow，不能凭印象写“用 Actions 就行”。
- 瘦身（onnxruntime CUDA provider、hf_xet 等）与最终模型交付形态，步骤 3 定。
- Mac 真机复核仍待任杰（原生拖放、冷启动等待、只读提示），步骤 4 再等他的结果。

## 8. 步骤 3 记录（2026-11-26，本轮；省额度模式，未派 Codex）

省额度模式：七天窗口仍 90%（2026-11-27 周五 11:58 北京时间重置），
五小时窗口自 11-23 起未再用 Codex、早已重置；本轮**未派 Codex（0 token）**，
全部工作由主代理亲手完成。开工前查过：git 干净、无在途 Codex 任务。

### 8.1 许可包：逐项实测重填，不是抄的

- `THIRD-PARTY-NOTICES.md` 落盘：§1 随包组件表按 `.venv` 里各
  `.dist-info/METADATA` 原文重填 22 项（含 tqdm 4.70.1 MPL-2.0 AND MIT、
  tokenizers 0.23.3 Apache-2.0、tkinterdnd2 0.7.0 MIT——后两者 METADATA
  无 License 字段，是按 classifier 核实的）；§2 模型（Whisper base MIT、
  opus-mt CC-BY-4.0 署名）；§3 FFmpeg 专节（x264 .so.165、x265 .so.215，
  GPLv2+，删不掉的原因与源码地址）；§4 其他二进制（PyInstaller
  bootloader GPLv2+ 含例外、onnxruntime 自带 ThirdPartyNotices.txt）；
  §5 tkdnd；§6 源码索取说明。
- `LICENSE`（MIT，版权人任杰）与 `GPL-2.0.txt`（系统 `/usr/share/
  common-licenses/GPL-2` 原文复制）落盘。
- 许可文件进包的坑：datas 目标写 `.` 只会落在 `_internal/` 里，包根目录
  看不到；按 ScribeDrop 的做法，构建完手工复制一份到包根目录
  （`cp LICENSE THIRD-PARTY-NOTICES.md GPL-2.0.txt dist/subtitle-tool/`），
  已写进 spec 注释——步骤 4 出跨平台包时把这一步写进构建脚本。

### 8.2 瘦身：只省下 11 MB，但量清了大头都在哪

- `hf_xet` 排除：huggingface_hub 的可选依赖，本产品只读本地模型、从不
  联网下载；spec 加 `excludes=['nvidia', 'hf_xet']`，重建后冻结版管线
  照常跑（见 8.4），省约 11 MB。11 MB 不大，但证明了“排除前先实测跑通”
  的做法是对的。
- onnxruntime 没有 CUDA provider 可裁：Linux CPU wheel 里只有
  `libonnxruntime.so`（34 MB）+ pybind（35 MB），没有 CUDA/TensorRT
  的 .so；“裁 CUDA provider”是 Windows 构建才有的话题，Linux 不用操心。
- 大头清单（冻结版应用本体 437 MB）：av.libs 81 MB、ctranslate2.libs
  80 MB、onnxruntime 69 MB、ctranslate2 67 MB、av 35 MB、numpy.libs
  23 MB——全是引擎本体，裁不掉。体积仍是本产品分发的最大短板，见反思。

### 8.3 模型交付形态拍板：分包（c），且已实现，不只是写进计划

- **决策 D3 最终定**：应用包 + 模型包分开发。实测体积：应用包 ZIP
  218.5 MB（解包 437 MB，.so 压缩率约 50%，比 11-25 全捆绑 ZIP
  662 MB 时估计的“几乎不压缩”要好——那次是模型 .bin 拉高了总量）；
  模型包 ZIP 约 213 MB（唯一内容 221 MB：opus CT2 82 MB + whisper
  base 139 MB + 少量元数据）。买家总下载约 432 MB，分两次下。
- 实现：`translation.py` 的 `DEFAULT_MODEL` 与 `subtitle_tool.py` 的
  `CACHE_DIR` 在冻结版先找程序旁边的 `models/` 与 `.hf-cache`，
  找不到才回落包内路径；spec 删掉模型 datas。源码运行不受影响
  （`sys.frozen` 不存在时走原路径，已实测）。
- **模型包打包陷阱**：`.hf-cache/hub` 里同一份 139 MB 权重以符号链接
  形式出现三次（`hub/blobs`、`models--…/blobs`、`models--…/snapshots`），
  `cp -rL` 或普通 zip 会把它复制三份，实测误打成 473–526 MB。模型包
  必须用保留符号链接的方式打包（`zip --symlinks` / tar），或只取唯一
  文件。步骤 4 打模型包时按这条办。
- 安装说明已按分包写法写好（README 新增“买家安装说明”一节）：两个包、
  解压到同一文件夹、检查 `models/.../model.bin` 在程序旁边、首次试手
  用包内 `samples/jfk-10s.wav`、SmartScreen/杀毒误报与 SHA-256 自验、
  缺模型怎么办、视频不上传。

### 8.4 自测冻结分支修好：冻结版自测第一次全程跑通

- 修法按计划倾向的 (b)：`gui.py` 的 `main()` 加 `--cli` 入口
  （`--cli` 后面的参数原样交给 `subtitle_tool.main()`，不打开窗口；
  源码运行同样可用）；`compare_bilingual` 在冻结版用
  `[sys.executable, "--cli", ...]` 做 CLI 对照，源码版走原命令。
  spec 补进自测用的两个样本（`jfk-opening.wav` 0.96 MB、
  `faraday-candle-lecture3.wav` 2.87 MB），否则冻结版自测在第一步
  就找不到样本。
- 实测（xvfb，冻结版，模型包在程序旁边）：**自测全过，约 71 秒，
  exit 0**——JFK 与法拉第两轮 GUI/CLI 复核数一致（法拉第 GUI 13.47 秒
  (18, 8)、CLI 16.73 秒 (18, 8)），取消、迟到取消、解码报错、单语重名、
  任务中关窗全部通过。11-25 挂起 280 秒的坑已填上。
- 另验两条：冻结版 `--cli` 外置模型双语轮（jfk-10s：2 条、复核 0
  提示 1，与源码轮一致）；外置模型移走后缺模型分支——先交付原文
  2 条、再中文报错、exit 1。源码版自测也重跑全过（约 77 秒），
  `translation.py` 自测 20 句 1.07 秒、峰值 188 MiB。

### 8.5 步骤 3 未完成 / 留待以后

- GitHub Actions 跨平台验证仍待办（步骤 2 留下的问题，步骤 4 做）。
- Mac 真机复核仍待任杰（原生拖放、冷启动等待、只读提示），步骤 4 再等。
- M4 计划 §4.6 两件遗留定案：**片段级回退**（只把术语处留英文）是引擎
  改动，推迟到 M4 之后的 v1.1，不进 M4；**“打开字幕文件”按钮**是小
  的买家体验改进，放进步骤 5 的打磨清单，不在本轮扩功能。
- 应用包 219 MB + 模型包 213 MB 仍重，网盘分发是唯一现实渠道；若以后
  找到更小的解码路径再回头瘦身，步骤 4 不为此返工。

## 6. 本轮反思与下一轮提醒

### 计划附记 · 2026-11-25 · M4 步骤 1（主代理；省额度模式，未派 Codex）
- **判断**：ScribeDrop 的打包脚本与许可文件是 M4 最好的参照——不是因为它写得花哨，而是它把两个最容易翻车的地方都摊开讲了：CUDA DLL 要删、删不干净就让构建失败；x264/x265 删不掉、就写明为什么在包里。我们的包将来也要过这两关，照抄它的流程、按实测重填数字，是比自己摸索聪明得多的路。
- **没核实的东西**：GitHub Actions 上跑 PyInstaller 出 Windows/macOS 包这条路，本轮只查了 ScribeDrop 的本地 bat，没验证 Actions workflow 能不能跑通——步骤 2 必须先验证再定跨平台方案，不能凭印象写“用 Actions 就行”。tqdm 的许可证也没重验，步骤 3 写许可包时逐项重验。ScribeDrop 解包 257.96 MB 这个数字是 M3 步骤 1 的 Codex 自述、我未独立复核，M4 的体积数字只认步骤 2 自己量的。
- **下一轮开工先看**：Codex 七天窗口 90%，2026-11-27 11:58（北京时间）才重置，之前仍按省额度模式走（最多 1 个最小 Codex 小步，能自己做的自己做）；tkinterdnd2 未进依赖是本轮挖出的缺口，步骤 2 先补；models/ 未进 git（已 gitignore），模型交付方式步骤 2 量完体积再定；Mac 真机复核仍待任杰，步骤 4 再等他的结果；片段级回退与复核报告窗口内入口是步骤 2/3 顺带定的事，别扩成新功能。

## 9. 步骤 4 记录（2026-11-27，本轮；未派 Codex）

额度：七天窗口按 11-23 的最后记录已于今日 11:58（北京时间）重置，省额度
模式自动失效；本轮仍未派 Codex（0 token），工作全部由主代理亲手完成——
workflow、构建脚本、文案都是自己能写好的活，按“单步只派真正需要它写
代码的活”的规矩，没烧额度。下轮若需 Codex，先以一次小调用确认窗口
确实已重置。

### 9.1 跨平台出包：Linux 腿跑通了，Windows/macOS 腿卡在仓库这一步

- 构建脚本 `scripts/build.py` 落盘（--app / --model-pack / --smoke /
  --verify / --all）：PyInstaller --clean --noconfirm 出应用包，许可文件
  复制到包根并断言，应用包里断言没有 models/，打应用 ZIP 并校验；
  模型包、冒烟、冻结版验证各有入口，全部在 build/ 下搭台、不污染 dist/。
- GitHub Actions 最小 workflow `.github/workflows/build.yml` 落盘：
  windows-latest + macos-latest + ubuntu-latest 三平台，Python 3.12，
  先查 ffmpeg、再装依赖、再 `build.py --app`、再 `build.py --smoke`
  （--cli --help 启动 + 单语转写 10 秒样本，识别模型走 M1 的首次下载
  约定）、最后上传应用包 ZIP。YAML 已解析验证。
- **没跑通的部分（需要任杰）**：gh 未登录（`gh auth status`：未登录任何
  GitHub 主机），本地仓库没有 remote。Actions 必须先有仓库才能跑，
  建仓库、选公开还是私有、推代码都是“发布”性质的决定，不能由助手
  自作主张。workflow 文件已备好，等他点头再建仓库、推上去跑第一次。
  Mac 真机复核（原生拖放、冷启动等待、只读提示）仍待他，macOS 包要等
  复核结果再定稿。

### 9.2 模型包符号链接陷阱：验证时真抓到一个，修掉了

- 经过：按 11-26 的老布局（模型包 = opus 目录 + .hf-cache/hub，保留符号
  链接）打好包、搭台验证时，冻结版自测在取消测试里报“取消未结束”。
  追查发现真因不是取消逻辑：冻结版报“无法加载识别模型 base”——
  build.py 搭台时用 Python zipfile 解压模型包，zipfile 不恢复符号链接，
  snapshots/model.bin 被解成装着路径文字的 76 字节小文件，模型自然
  加载不了。取消测试只是恰好撞上这个报错事件，先报了“取消未结束”。
- 教训：Python zipfile 解压 ≠ unzip 命令解压，验证搭台的方式要和买家
  的解压方式一致；更深一层：Windows 自带解压同样不恢复 Unix 符号链接，
  老布局的模型包在 Windows 买家手里一样会坏——11-26 的验证是在 Linux
  上用 cp -r 搭台的，没覆盖到这一层。
- 修法：模型包改成全实文件，不用任何符号链接。内容只有 models/ 下
  两个子目录：opus-mt-en-zh-ct2-int8（原样拷）+ whisper-base（从
  .hf-cache 快照里按真实路径拷出 model.bin、config.json、tokenizer.json、
  vocabulary.txt 4 个文件）。subtitle_tool.load_asr 加 _asr_model_dir：
  模型包在旁边时直接用 models/whisper-base 这个普通目录，不走 HF 缓存、
  不下载；没有时回落 M1 的做法（按名字走缓存，首次可联网下载）。
  README 买家安装说明已同步新布局（检查两个 model.bin 是否在程序旁边）。
- 实测数字：应用包解包 437 MB（du），应用 ZIP 218.5 MB（与 11-26 一致）；
  模型包 ZIP 207.3 MB，解包 233.5 MB（11-26 写的 221 MB 是估算口径，
  本轮以解压实测 233.5 MB 为准）。冻结版自测重跑通过（xvfb，约 82 秒；
  法拉第 GUI 13.58 秒 (18, 8)、CLI 15.86 秒 (18, 8) 一致）；冒烟通过
  （冻结版 --cli --help + 单语转写 jfk-10s，2 条，144 字节；识别模型
  走首次下载，约 140 MB 从 HF 拉下来，跑通）。

### 9.3 “打开字幕文件”按钮（步骤 5 打磨清单，顺手做了）

- gui.py 加按钮：完成（或翻译失败但已交付原文）后可用，点一下用系统
  默认程序打开第一份字幕（双语优先）；打不开时中文告诉去哪个文件夹
  手动打开。输出文件按本轮开始时间过滤，免得把以前跑出来的旧字幕也
  算进来；清空列表后按钮随之禁用。
- 自测已断言：完成后按钮可用、点它会打开 .en-zh.srt；清空后禁用；
  解码报错未出字幕时禁用。源码版自测与冻结版自测均全过。

### 9.4 步骤 5 草稿

- M4-STEP5-DRAFT.md 落盘：定价 ¥19.9（前十单 9.9 元可选）、闲鱼口吻
  上架文案（先讲买到什么、再讲价、再讲不能做什么）、60–90 秒演示脚本
  （含“打开字幕文件”按钮的镜头）。待任杰确认：定价、前十单打法、
  LICENSE 版权人写法、交付 ZIP 要不要改名。
- 步骤 5 未完成：文案是草稿，Windows/macOS 包没出来之前不上架。

### 9.5 步骤 4 未完成 / 留待以后

- GitHub Actions 首次跑通：等任杰建仓库（公开/私有由他定）并推代码。
- Mac 真机复核仍待任杰；macOS 包等复核结果再定稿。
- 步骤 6 验收（干净目录解压即用、断网跑通、README 同步 M4、成品打包
  进 files/）待步骤 4、5 定稿后做。

### 9.6 步骤 6（Linux 腿，2026-11-28）——干净目录验收通过，修掉两个缺陷

- 本轮先按反思 #14 的要求以一次最小 Codex 调用确认额度：七天窗口确实已重置——
  secondary 29%（11-23 时 90%），下次重置 12-03 17:00（北京时间）；primary 1%，
  15:37 重置。探针 16,454 token；其余工作全部主代理亲手完成。
- 买家式验收（干净目录 + `unzip` 命令 + README 布局 + 断网）挖出阻塞缺陷：README 教
  买家把 models/ 解压到程序文件夹**旁边**，代码在冻结版只找程序文件夹**里面**；
  11-27 的搭台验证一直用的里面布局，所以全过、这个错没露出来。修前断网复现：4 秒即报
  “无法加载识别模型 base”，一个字幕都没出。修法：`subtitle_tool._asr_model_dir()` 与
  `translation._default_model_dir()` 两处都认（先里面、再旁边）；`build.py::verify()`
  两种布局各跑一遍冻结版自测，免得再犯。
- 另修一处小的：README 让买家拖“包里自带的 samples/jfk-10s.wav”，但它只在
  `_internal/samples/` 里；构建时再复制一份到包根，README 步骤 1 与试手段落已按实物改写。
- 实测（详见 samples/M4-ACCEPTANCE.md）：README 布局断网双语轮修后通过（2 条，复核 0
  提示 1，约 7.8 秒）；里面布局对照组一致；冻结版自测两轮均过（旁边布局法拉第 GUI
  12.93 秒 (18, 8)、CLI 15.07 秒 (18, 8)）；应用包重建 218,800,923 字节
  SHA-256 `d947e30d…`，模型包未变 `af34b61e…`。
- 步骤 6 未完成：Windows/macOS 腿待仓库与 Actions；成品打包进 files/ 待定价与 ZIP
  改名定稿；Mac 真机复核仍待任杰（甲流住院，预计 11-30 康复，本轮不催）。
