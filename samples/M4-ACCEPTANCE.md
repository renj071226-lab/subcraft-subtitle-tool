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
