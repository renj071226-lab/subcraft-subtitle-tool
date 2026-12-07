# M4 验收记录（打包交付：干净目录解压即用）

> 状态：步骤 6 的 Linux 腿已验证通过（本轮实测，见下表）；Windows/macOS 腿待 GitHub Actions 首次跑通与任杰 Mac 真机复核（见待补清单）。
> 验收人：主代理（Muse）亲自跑过下面每一条命令，数字均为实测；没测过的写“未测”，不估算。
> 日期：2026-11-28。对应提交：见文末。本轮 Codex 用量：探针 1 次 16,454 token（按反思 #14 的要求，先以一次小调用确认七天窗口确实已重置；其余工作全部由主代理亲手完成）。

## 怎么复现（买家式）

```bash
cd products/subtitle-tool
rm -rf build/verify-step6 && mkdir -p build/verify-step6 && cd build/verify-step6
# 注意：别用 /tmp——它是 512MB tmpfs，放不下 426MB 的包 + 约 670MB 解包；用磁盘上的干净目录
unzip ../../dist/subtitle-tool-app.zip
unzip ../../dist/subtitle-tool-models.zip
unshare -n ./subtitle-tool/subtitle-tool --cli subtitle-tool/jfk-10s.wav --bilingual
```

关键在于是用 `unzip` 命令解压、按 README 的布局（models/ 在程序文件夹旁边），
而不是构建脚本的搭台方式（Python zipfile、模型在程序文件夹里面）。两种布局
程序都要认，见“本轮挖出的缺陷”。

## 机器与版本

- 机器：4 vCPU、内存 7 GiB 的服务器虚拟机（本次运行配额为共享 1.5 核），无独显。**不是
  M4-PLAN 要求的买家笔记本；以下耗时只代表该机器，不能冒充笔记本验收。**
- 软件：Python 3.12.3；PyInstaller 6.22.3；系统 ffmpeg 8.1.2；unzip 6.00。
- 识别模型：faster-whisper `base`（模型包内 `models/whisper-base`，实文件）；
  翻译模型：`models/opus-mt-en-zh-ct2-int8`（模型包内，实文件）。

## 本轮挖出的缺陷（已修）

**缺陷 1——模型路径只认“里面”，不认“旁边”（阻塞级）**：README 第 2 步教买家把模型包
“解压到同一个文件夹里，让 `models` 文件夹出现在 `subtitle-tool` 程序旁边（不是里面）”，
但 `subtitle_tool._asr_model_dir()` 与 `translation._default_model_dir()` 在冻结版只查
`sys.executable` 所在目录下的 `models/`，也就是程序文件夹**里面**。构建脚本的搭台验证
（`stage_app_with_models`）一直是把模型解压到里面，所以 11-27 的验证全过、这个错一直没露出来。

- 复现（修前，README 布局，断网 `unshare -n`）：冻结版 CLI 双语轮 4 秒即报
  “无法加载识别模型 base。请检查模型名称或本地目录；首次使用需要联网下载权重。”，
  一个字幕文件都没出。联网时它会改走首次下载（约 140MB），断网的买家直接卡死。
- 修法：两个查找函数都改成两处都认——先查可执行文件所在目录下的 `models/`，再查上一级
  目录下的 `models/`（即 README 布局）。两处都找不到时仍走 M1 的首次下载回落，不改契约。
- 另：`scripts/build.py::verify()` 现在两种布局各跑一遍冻结版 `--self-test`（里面布局
  `verify-stage` + 旁边布局 `verify-stage-beside`），免得下次只验一种、另一种又在买家手里坏掉。

**缺陷 2——试手示例埋在 `_internal/` 里（小）**：README 让买家“把包里自带的
`samples/jfk-10s.wav` 拖进去”，但示例音频只在应用包的 `_internal/samples/` 里，买家
不翻实现细节根本找不到。修法：构建时再复制一份 `jfk-10s.wav` 到包根目录（与 LICENSE
同级，`_internal/samples/` 那份留着供冻结版 `--self-test` 用）；README 步骤 1 与试手段落
已按实物改写（“打开 `subtitle-tool` 文件夹，里面有程序、示例音频 `jfk-10s.wav`……”）。

## 实测结果

| 检查项 | 命令 / 做法 | 结果 |
| --- | --- | --- |
| 买家式解压（`unzip` 命令） | 干净目录里 `unzip` 两个 ZIP | 通过：应用包解出 `subtitle-tool/` 文件夹（含程序、LICENSE、GPL-2.0.txt、THIRD-PARTY-NOTICES.md、示例音频 `jfk-10s.wav`）；模型包解出 `models/`（`whisper-base` 4 个文件 + `opus-mt-en-zh-ct2-int8` 6 个文件，全实文件，无符号链接） |
| README 布局 + 断网双语轮 | `unshare -n ./subtitle-tool/subtitle-tool --cli subtitle-tool/jfk-10s.wav --bilingual` | **修前失败**（见缺陷 1）；**修后通过**：2 条中英成对，复核 0 项、提示 1 项，约 7.8 秒；原文与双语 SRT/TXT 四份文件齐全，时间轴合法 |
| 里面布局 + 断网双语轮 | models/ 移进 `subtitle-tool/` 文件夹内，同样命令 | 通过（对照组）：2 条，复核 0、提示 1，与 README 布局一致；证明缺陷只在路径查找，不在引擎 |
| 冻结版自测（两种布局） | `python3 scripts/build.py --app --verify`（PyInstaller 重建 + 两轮 `--self-test`，xvfb） | 通过：里面布局与旁边布局的自测均 exit 0；旁边布局那轮法拉第 GUI 12.93 秒 (18, 8)、CLI 15.07 秒 (18, 8)，与 11-27 记录一致；JFK 单语重名、取消、迟到取消、关窗等项均过 |
| 应用包断言 | 构建脚本内断言 | 通过：包根有 LICENSE/THIRD-PARTY-NOTICES.md/GPL-2.0.txt 与示例音频；包内无 `models/`；`_internal/glossary.json` 在 |
| 模型包未变 | SHA-256 对照 | 模型包与 11-27 一致：`af34b61e…`（207,279,160 字节）；应用包重建后 218,800,923 字节，SHA-256 `d947e30d…`（比 11-27 的 218,527,939 字节多 272,984 字节，即包根示例音频） |

## 待补清单（需任杰 / 跨平台）

- GitHub 仓库（公开/私有、由他建并推代码）→ Actions 首次跑通 → Windows/macOS 应用包；本轮未动（他因甲流住院，预计 11-30 康复，暂不催）。
- Mac 真机复核（原生拖放、冷启动等待、只读提示）仍待他；macOS 包等复核结果再定稿。
- 定价 ¥19.9（前十单 9.9 元可选）、LICENSE 版权人写法、交付 ZIP 改名（README 文件表里写的
  `subtitle-tool.zip` 与实物 `subtitle-tool-app.zip` 对不上，等他定名后统一改）仍待他点头。
- 片段级回退推迟到 M4 之后的 v1.1（11-26 已定），不在本轮范围。

## 2026-11-30 重建记录：应用包跟上 v1.1 步骤 1 + 修汇总行误报

> 本轮 Codex 用量：0 token，全部工作由主代理亲手完成。额度：最新会话
> （11-29）五小时窗口 33%、七天窗口 35%，12-03 17:00（北京时间）重置，
> 余量充足；但本轮的活（重建 + 验证 + 一行文案修）都不需要 Codex，没烧额度。

**为什么重建**：11-28 重建的应用包是在 v1.1 步骤 1（片段级回退，11-29）
落地之前打的，包里的引擎还是整句回退的老版本——交付物比源码落后一步。
本轮用 `build.py --app` 重打，并用 `build.py --verify` 两布局各跑一遍
冻结版自测。

**重建时挖出的小缺陷——汇总行误报（已修）**：买家式验证（README 布局 +
断网 `unshare -n`）跑法拉第双语轮，CLI 打印“翻译完成，6 条有译文，9 条
保留英文待核对。”，但 SRT 里实际只有 5 条没有中文（4 条整句回英文 +
1 条可疑尾句），另 4 条是有中文译文的片段回退（cue 2、3、10、13）。根子
在 `subtitle_tool.py` 的计数：它把“带‘术语待核对’类复核项的 cue”都算
成保留英文，v1.1 之前整句回退 = 带复核项，两者碰巧相等，v1.1 把两者拆开
后这行就报大了。修法：只数中文行本身就是占位说明的 cue（中文行含
`（术语待核对，见英文）`或`（尾句待核对，见英文）`），片段回退的 cue
不再计入。源码轮与冻结版轮现均打印“10 条有译文，5 条保留英文待核对。”，
与 SRT 内容一致。

**实测结果**：

| 检查项 | 结果 |
| --- | --- |
| 冻结版自测（两种布局） | 通过：里面布局与旁边布局均 exit 0；第一轮（修前包）法拉第 GUI 12.40 秒 (18, 8)、CLI 14.21 秒 (18, 8) |
| 买家式法拉第双语轮（README 布局 + 断网，新包） | 通过：15 条，复核 18、提示 8；SRT 与 11-29 源码轮存档**逐字一致**；整句回英文 4 条、片段 inline 标记 4 处，与 v1.1 验收一致 |
| 源码版自测 | bilingual 自测 103/103；GUI 自测 xvfb 下通过（约 68 秒）；翻译模块 20 句 1.00 秒、峰值 191 MiB |
| 应用包 | 重建后 218,802,971 字节，SHA-256 `54432112…`（11-28 版 `d947e30d…`）；解包 455.9 MB（唯一文件计） |
| 模型包 | 未变：207,279,160 字节，SHA-256 `af34b61e…`，与 11-27/11-28 一致 |

**待补清单更新**：v1.1 步骤 1 已进包（上文“片段级回退推迟到 M4 之后”
那条已兑现）；其余待补不变——GitHub 仓库与 Actions、Mac 真机复核、
定价与 ZIP 改名仍等任杰（他甲流住院，预计今日 11-30 康复，本轮不催）。

## 对应提交

- e75006a（6 个文件：subtitle_tool.py、translation.py、scripts/build.py、README.md、M4-PLAN.md、samples/M4-ACCEPTANCE.md）。

## 2026-12-02 重建：跟上 v1.1 步骤 2 + 交付包改名

- 原因有二：(1) v1.1 步骤 2 改了引擎（`senses` 未定时的片段回退），
  11-30 的包还是步骤 1 的引擎；(2) 任杰 12-01 晚拍板产品名「SubCraft
  字幕工坊」，两个 ZIP 已改名（`SubCraft-字幕工坊-应用包.zip` /
  `SubCraft-字幕工坊-模型包.zip`，构建脚本与 Actions workflow 已同步；
  包内文件夹仍叫 `subtitle-tool`）。
- 应用包重建后 218.8 MB，SHA-256 `2f1248ed…`（11-30 版 `54432112…`）；
  模型包未变 `af34b61e…`。冻结版自测两种布局均通过（日志
  `build/verify-2026-12-02-step2.log`）：里面布局法拉第 GUI 13.74 秒
  (18, 8)、CLI 13.83 秒 (18, 8)；旁边布局 GUI 12.32 秒 (18, 8)、
  CLI 13.18 秒 (18, 8)。
- 汇总行已自动跟上新引擎：法拉第双语轮现打印“12 条有译文，3 条保留
  英文待核对。”（11-30 包是 10/5），与 SRT 内容一致——11-30 修的那
  个计数口径（只数中文行本身就是占位说明的 cue）在步骤 2 之后仍然成立。
- 步骤 5 定稿文案里的法拉第比例已同步改为 12 条有中文（其中 6 条片段
  标记）、3 条保留英文；定价 ¥49.9 / 引流价 ¥29.9、产品名均已定稿，
  见 `M4-STEP5-DRAFT.md`。

## 2026-12-03 重建：跟上 v1.1 步骤 3 + 修久候提示的旧标签竞态

- 原因有二：(1) v1.1 步骤 3 改了引擎（多术语复句放宽，法拉第 cue 7
  保住中文）；(2) 重建验证时冻结版自测在“旁边布局”失败，挖出一个
  真缺陷——`gui.py` 的久候提示用上一轮残留的 `_last_progress`：
  中途取消发生在“识别语言”阶段时，旧标签带着旧时间戳留着，新任务
  刚启动、队列还空着，提示立刻用旧标签在状态行写一句错阶段的
  “还在跑”，自测的阶段断言随之失败（里面布局因线程调度先拿到
  “提取音频”事件而通过，是竞态、不是两布局真有差别）。已修：
  `start()` 里重置 `_last_progress`，并写明原因的注释。
- 应用包重建后 218,808,739 字节，SHA-256 `5b0665fc…`（12-02 版
  `2f1248ed…`）；模型包未变 `af34b61e…`。冻结版自测两种布局均通过
  （日志 `build/rebuild-2026-12-03-v11step3b.log`）：里面布局法拉第
  GUI 13.46 秒 (18, 8)、CLI 13.89 秒 (18, 8)；旁边布局 GUI 12.66 秒
  (18, 8)、CLI 14.42 秒 (18, 8)。第一次重建的日志
  `build/rebuild-2026-12-03-v11step3.log` 留存了失败现场：旁边布局在
  双语轮 JFK 报“后台阶段有误”，阶段序列以“识别语言”开头。
- 汇总行已自动跟上新引擎：法拉第双语轮现打印“13 条有译文，2 条保留
  英文待核对。”（12-02 包是 12/3），与 SRT 内容一致。
- 步骤 5 定稿文案里的法拉第比例已同步改为 13 条有中文（其中 7 条片段
  标记）、2 条保留英文。

## 2026-12-04 核对 Actions 三平台包 + 修 Linux 腿两处真缺陷

- 背景：12-03 的 Actions run 47036848632（commit a571781）三平台已出包，
  本轮按 #21 的待办逐一核对。结构检查三包全过：ZIP 完整性无错；包根
  均有 LICENSE、THIRD-PARTY-NOTICES.md、GPL-2.0.txt 与试手样例
  jfk-10s.wav；包内无模型权重；macOS 101,427,063 字节（SHA
  `abbf45ec…`）、Ubuntu 222,101,848 字节（`9813f810…`）、Windows
  111,519,244 字节（`7033f58d…`）。本地 dist 两个包与 12-03 日志一致
  （应用包 `5b0665fc…`、模型包 `af34b61e…`）。
- 缺陷 1——ubuntu-latest 的包在买家机器上启动即死：买家式验证（干净
  目录 + `unzip` + 模型包放旁边 + 断网）时，冻结版报
  `ImportError: ... libtcl8.6.so: version 'GLIBC_2.42' not found`。本机
  glibc 是 2.39（Ubuntu 24.04），而 ubuntu-latest 的 runner 现已带
  glibc 2.42——CI 自身冒烟在同镜像上跑，全过、看不见这个问题。结论：
  该包要求 glibc ≥ 2.42，连 Ubuntu 24.04 买家都跑不了。已修：workflow
  矩阵的 Linux 腿钉在 ubuntu-22.04（glibc 2.35），并在 workflow 里写明
  原因（commit e8e7b50；PyInstaller 的规矩是在最老的基线上构建）。
- 缺陷 2——22.04 的包能启动、但转写报“抽取音频失败”：新包（run
  47266149545，`74e40354…`）在本机买家式验证时，`--cli --help` 正常，
  单语转写 0.5 秒即报抽取音频失败。根因已定位：冻结版启动器把包内
  `_internal/` 写进 LD_LIBRARY_PATH，ffmpeg 子进程继承后先加载包里
  旧版 libstdc++.so.6（22.04 的 GCC 11/12，最高 GLIBCXX 3.4.30），再
  加载系统 ffmpeg 8.1.2 自己的依赖（libjack、librubberband、libopenmpt
  等）就报 GLIBCXX_3.4.31/32 缺失、直接退出；本机直接跑 ffmpeg 同样
  命令是通的。已修（commit 517a520）：新增 `subtitle_tool.system_tool_env()`，
  起 ffmpeg / open / xdg-open 子进程前把 LD_LIBRARY_PATH 与
  DYLD_LIBRARY_PATH 恢复成启动器保存的 *_ORIG（启动器 strings 里确认
  有 LD_LIBRARY_PATH_ORIG），没有保存值就删掉；PATH 等其余变量原样
  保留。`gui.py` 的“打开字幕文件”（open/xdg-open）与 `gui_engine.py`
  自测里的 ffmpeg 转码同走这个 helper；冻结版自身重调（`--cli` 对照）
  不受影响，启动器自己会处理库路径。自测新增 `clean-env` 用例（源码
  自测通过，0.034 秒）。
- 本地验证（修复后重建，SHA-256 `0fdd4c37…`，218,809,564 字节，模型包
  未变 `af34b61e…`）：源码自测 9 项全过；`build.py --verify` 两种布局
  冻结版自测均通过（日志 `build/verify-2026-12-04.log`）：里面布局
  法拉第 GUI 12.59 秒 (18, 8)、CLI 14.47 秒 (18, 8)；旁边布局 GUI
  12.80 秒 (18, 8)、CLI 14.52 秒 (18, 8)。
- Actions 新一轮 run 47268378747（commit 517a520，含上述两处修复）：
  macOS 与 Windows 腿已通过；Ubuntu 22.04 腿截至本轮收工仍在跑——
  卡在“安装 ffmpeg（ubuntu）”即 `apt-get update` 一步超过 14 分钟，
  是 runner 侧 apt 源慢，与产品代码无关（job 超时 45 分钟）。该腿的
  新包（产物名改叫 SubCraft-ubuntu-22.04）出齐后，仍须按买家式验证
  在本机（glibc 2.39）跑一遍单语 + 双语轮才算闭环；旧的三平台包
  （run 47036848632）Linux 腿有上述缺陷，不可作交付用。
- 另记：三轮 run 的 annotations 里都有 actions/checkout@v4、
  setup-python@v5、upload-artifact@v4 的 Node.js 20 弃用警告（被强制
  跑在 Node.js 24 上，构建本身不受影响）。升到 v5/v6 是小清理，下一轮
  顺手做，别单独为它再触发一轮构建。

## 2026-12-05 Actions run 47478164565 三平台包核对 + Ubuntu 22.04 腿买家式验证闭环

- 背景：12-04 的 Actions run 47268378747（commit 517a520）Ubuntu 22.04 腿
  在“安装 ffmpeg（ubuntu）”一步挂住 45 分钟、被 job 超时取消（apt 源无
  响应，构建本身没开始）；macOS/Windows 腿已通过。本轮先修 workflow 再
  重跑，Ubuntu 腿闭环。
- workflow 加固（commit 85f4820，已推送）：(1) apt 步骤改重试循环——单次
  `apt-get update` / `install` 各限 3 分钟（`timeout 180`），最多 3 次，
  三次都失败直接失败，并给该步加 `timeout-minutes: 12`，不让一次 apt 挂
  住耗完整轮；(2) actions 升到 Node 24 大版本：checkout v4→v5、
  setup-python v5→v6、upload-artifact v4→v5。另记：升完后 checkout 与
  setup-python 的 Node 20 警告消失，但 upload-artifact@v5 仍报 Node 20
  弃用——查最新 release，三个 actions 的当前大版本都是 v7（checkout
  v7.0.1、setup-python v7.1.0、upload-artifact v7.0.2）；警告本身不影响
  构建，下一轮再把三个统一升到 v7，别单独为它再触发一轮构建。
- 新一轮 run 47478164565（commit 85f4820，workflow_dispatch）：三腿全过。
  Windows 2m15s、macOS 1m10s、Ubuntu 22.04 2m7s。Ubuntu 腿日志确认新 apt
  脚本已跑、一次成功（无 "apt attempt … failed" 行）。产物：macOS 应用包
  101,419,585 字节（SHA `eb7049ba…`）、Windows 111,513,125 字节
  （`6ca6e8ce…`）、Ubuntu 22.04 220,545,961 字节（`dfeb8ebc…`）；模型包未
  变 `af34b61e…`（207.3 MB）。
- run 47268378747（commit 517a520）的 macOS/Windows 包结构核对（本轮补做）：
  ZIP 完整性通过；包根均有 LICENSE、THIRD-PARTY-NOTICES.md、GPL-2.0.txt
  与试手样例 jfk-10s.wav；包内无模型权重。macOS 101,428,468 字节
  （`d4c40344…`）、Windows 111,520,543 字节（`9dcafe8e…`），比 12-03 的
  47036848632 版各大 1 KB 左右（含 517a520 的 clean-env 修复）。
- run 47478164565 的 macOS/Windows 包结构核对：同上四项全过，包内无模型
  权重。注：新旧两轮的包只差 workflow 文件与文档，产品代码同为 517a520
  之后无改动；macOS/Windows 腿 CI 冒烟已过，本机无法运行这两个平台的包，
  结构核对即为本机可做的上限。
- Ubuntu 22.04 腿买家式验证（干净目录 + `unzip` + 模型包放旁边 + 断网，
  本机 glibc 2.39，日志
  `hidden_files/ci-verify-2026-12-05/buyer-ubuntu2204.log`）：四轮全过。
  (1) 单语 jfk-10s：exit 0，2 条，7.5 秒。(2) 双语 jfk-10s：exit 0，2 条，
  复核 0 提示 1，6.4 秒，与 11-28 记录一致。(3) 单语法拉第 89.7 秒：
  exit 0，15 条，11.7 秒。(4) 双语法拉第：exit 0，15 条，“13 条有译文，
  2 条保留英文待核对”，复核 18 提示 8，14.3 秒——与 v1.1 步骤 3 的期望值
  完全一致；双语 SRT 与 TXT 与 12-03 存档逐字节一致（`cmp` 通过）。
  单语 SRT 与存档只有时间戳漂移（首条结尾 4.860 vs 5.120 秒，最大约
  0.26 秒，文本与 15 条分段一致），是已知的 ASR 分段漂移（#16），不是回
  归。glibc 核查：包内 libtcl8.6.so 最高要求 GLIBC_2.35，启动器最高
  2.14，本机 2.39——12-04 的缺陷 1（要求 2.42、买家机器启动即死）在此包
  上已不存在。缺陷 2（libstdc++ 污染致 ffmpeg 失败）四轮均未出现，
  音频提取全部正常。
- 结论：M4 步骤 6 的 Linux 腿至此闭环——22.04 构建的包在本机买家式验证
  下单语、双语均通过，输出与源码轮存档一致。三平台包（run 47478164565）
  均为当前可交付版本。仍待任杰：上架拍板；“打开字幕文件”修复的 Mac 真
  机复验。

## 2026-12-06 · actions 升 v7 后的三平台包核对与买家式验证

- run 47607504726（commit ce50bb9，workflow_dispatch）：三腿全过。
  Windows 2m41s、macOS 1m15s、Ubuntu 22.04 1m56s。Ubuntu 腿 apt 一次成
  功，未触发重试（日志里唯一的 "apt attempt" 行是脚本本身的 echo）。
  全量日志 332 KB：`"node.js 20"` 出现 0 次，Node 20 弃用警告已消失；
  剩下的是已知无害项（HF Hub 未登录提示、ctranslate2 的 MPS 提示、
  PyInstaller 的 ntdll 警告、checkout 的 git 配置 hint）。
  三个 actions 在日志里确认按 v7 跑（checkout v7.0.1、setup-python
  v7.1.0、upload-artifact v7.0.2）。
- 新三平台包：macOS 101,419,138 字节（SHA `3650cd5d…`）、Windows
  111,512,013 字节（`0036ffbb…`）、Ubuntu 22.04 220,545,427 字节
  （`dbd3e223…`）；模型包未变 `af34b61e…`（207.3 MB）。与 12-05 的
  47478164565 版相比每包小几百字节——只有 workflow 文件改了，产品代码
  未动，体积差是构建时间戳一级的抖动，不是内容变化。
- 三包结构核对全过：ZIP 完整；包根均有 LICENSE、THIRD-PARTY-NOTICES.md、
  GPL-2.0.txt 与试手样例 jfk-10s.wav；包内无模型权重——grep 到的 19 处
  全是 faster_whisper/ctranslate2 的库代码与自带的 silero VAD 模型
  （依赖的一部分，不是交付的识别/翻译权重），无 models/ 目录、无
  model.bin、无 opus-mt 权重。
- Ubuntu 22.04 腿买家式验证（干净目录 + `unzip` + 模型包放旁边 + 断网，
  本机 glibc 2.39，日志
  `hidden_files/ci-verify-2026-12-06/buyer-ubuntu2204/buyer-runs.log`）：
  四轮全过。(1) 单语 jfk-10s：exit 0，2 条，8.0 秒。(2) 双语 jfk-10s：
  exit 0，2 条，复核 0 提示 1，6.3 秒——与本轮新存的
  samples/jfk-10s.en-zh.srt/.txt 逐字节一致（`cmp` 通过），存档当天就
  兑现了价值。(3) 单语法拉第 89.7 秒：exit 0，15 条，12.8 秒。
  (4) 双语法拉第：exit 0，15 条，“13 条有译文，2 条保留英文待核对”，
  复核 18 提示 8，15.0 秒；双语 SRT 与 TXT 与 12-03 存档逐字节一致。
  glibc 核查：包内 libtcl8.6.so 最高要求 GLIBC_2.35，启动器最高
  2.14——12-04 的缺陷 1 在此包上仍不存在；缺陷 2（libstdc++ 污染致
  ffmpeg 失败）四轮均未出现。
- 结论：三平台包（run 47607504726）均为当前可交付版本，取代 12-05 的
  47478164565 版。仍待任杰：上架拍板；“打开字幕文件”修复的 Mac 真机
  复验。证据（下载的三个 ZIP 与买家目录）存
  `hidden_files/ci-verify-2026-12-06/`。

## 2026-12-07 · Mac 真机复验通过 + 上架图

- Mac 真机复验通过（任杰今早在本人 Mac 上跑 release
  `mac-recheck-2026-12-06`，即 12-06 构建的 macOS 包 101,419,138
  字节）：jfk-10s 生成字幕后点“打开字幕文件”正常打开。12-02 查出的
  -10814 缺陷（无 .srt 关联程序时 open 失败且无提示）修复确认有效。
  M4 最后一项待验关闭，M4 正式完成。
- 上架图 5 张（`products/subtitle-tool/listing/`，900×1200）：01 主图、
  02 真实窗口截图、03 字幕样张、04 买到什么/安装三步、05 先说明白。
  截图为本轮 xvfb 下真实 GUI 运行（jfk-10s 双语 2 条，复核 0 提示 1；
  CLI 对照与 `samples/jfk-10s.en-zh.srt/.txt` 逐字一致）；样张引真实输出
  （JFK cue 1、法拉第 cue 7）。5 张逐张验过，文字与数字均与
  M4-STEP5-DRAFT 定稿一致。
- 仍待任杰：传百度网盘链接并发闲鱼（上架图已备好）。
