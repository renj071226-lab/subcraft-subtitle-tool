# M2 验收记录（初稿，JFK 30 秒样本部分）

> 状态：初稿，只覆盖 JFK 样本与 CLI 行为。M2-PLAN 步骤 4 样本矩阵里其余项见末尾待补清单。
> 验收人：主代理（Muse）亲自跑过下面每一条命令，数字均为实测；没测过的写“未测”，不估算。
> 日期：2026-11-19。对应提交：M2 步骤 3 完成（`subtitle_tool.py` 接入 `--bilingual`）。

## 怎么复现

```bash
cd products/subtitle-tool
.venv/bin/python subtitle_tool.py samples/jfk-opening.wav            # M1 原文模式
.venv/bin/python subtitle_tool.py samples/jfk-opening.wav --bilingual # 双语模式（先复制 wav 到 /tmp 再跑，避免改写 samples/ 里的原文样本）
.venv/bin/python bilingual_subtitles.py   # 双语模块自测
.venv/bin/python fallback_stats.py        # 20 句回退率基线
```

注意：双语模式只转写一次（开词时戳），原文输出与双语输出共用同一批片段。
所以同一文件在两种模式下分段可能不同（JFK 样本：纯 M1 是 6 条，双语轮是 5 条），
这是有意取舍——同一轮内两份字幕的文本和时间完全一致。

## 机器与版本

- 机器：AMD EPYC 9D25，4 vCPU，内存 7.7 GiB，无独显。**这是服务器虚拟机，不是
  M2-PLAN 要求的 4 核/8GB 无独显笔记本；以下耗时和内存只代表该机器，不能冒充笔记本验收。**
- 软件：Python 3.12.3；faster-whisper 1.2.1；ctranslate2 4.9.0；sentencepiece 0.2.3；系统 ffmpeg。
- 识别模型：faster-whisper `base`，HF 缓存快照 `ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66`。
- 翻译模型：Helsinki-NLP opus-mt-en-zh，原生包 opus-2020-07-17.zip
  （SHA256 `ab90e5583fa3ec46d8c5c50f106cbd65221978cd052c7e2059981439325ae24b`），
  HF revision `408d9bc410a388e1d9aef112a2daba955b945255`；经官方 converter 转 CT2 INT8，
  目录 `models/opus-mt-en-zh-ct2-int8`，约 82 MiB。权重包内 LICENSE 为 CC-BY-4.0（可商用，须署名）。

## 实测结果

| 检查项 | 命令 | 结果 |
| --- | --- | --- |
| M1 回归 | `subtitle_tool.py samples/jfk-opening.wav` | 约 12.4 秒；6 条字幕，与已提交的 `samples/jfk-opening.srt` 逐字一致 |
| 双语端到端 | `subtitle_tool.py <副本>.wav --bilingual` | 墙钟 11.6 秒；峰值子进程 RSS 458 MiB；5 条双语 cue |
| 双语输出 | `jfk-opening.en-zh.srt` / `.txt`（见 samples/） | 时间轴合法（0.34–28.68 秒，无重叠、不倒退）；中英逐 cue 成对；复核汇总“复核 0 项，提示 3 项” |
| 覆盖保护 | 已有双语文件时再跑 `--bilingual`（不加 `--force`） | exit 1，中文提示，旧文件未动；加 `--force` 可覆盖 |
| 中文/空格路径 | `/tmp/课程资料/第 1 课 English intro.wav --bilingual` | 跑通，5 条双语 cue |
| 缺模型 | `--translation-model /tmp/no-such-model` | exit 1，中文报错含路径和解决办法；无残缺双语文件，无暂存残留 |
| 非英语关卡 | `--language zh` + `--bilingual` | 只出原文，无双语文件，exit 0 |
| 双语模块自测 | `bilingual_subtitles.py` | 52/52 通过（含中文数字识别 12 项、复核分级 3 项） |
| 回退率基线 | `fallback_stats.py`（20 句短句，无词时戳） | 术语整句回退 2/20、尾句整句回退 2/20、仅提示级 5/20、完全干净 11/20 |

说明：回退率基线是无词时戳的保守数字——真实 CLI 有 faster-whisper 词时戳，
拆分回退会更少；且只有 20 句短句，不能代表长视频的回退率。

## 样例（JFK 样本，双语输出原文）

```text
1
00:00:00,340 --> 00:00:06,060
Vice President Johnson, Mr. Speaker, Mr. Chief Justice,
约翰逊副总统、议长先生、首席大法官先生,

4
00:00:18,700 --> 00:00:23,100
We observe today not a victory of party,
我们今天看到的不是党的胜利
```

完整输出见 `samples/jfk-opening.en-zh.srt` / `samples/jfk-opening.en-zh.txt`。

## 已知问题

1. 末尾残句：最后一条 “but a celebration of freedom, symbolizing an end” 是 30 秒硬切造成的残句，
   未被标“可疑尾句”（结束于 28.68 秒，离媒体结尾超过 350ms 阈值，模块无法判断句子不完整）。
   这是 M1 已知的尾部问题，本轮未修；样本保留原样作回归用，不把重生成的同一残句当正确答案。
2. “Reverend clergy, fellow citizens.” 译成“牧师 同胞们”，读着像两个词硬拼，未被任何检查触发。
   无复核项不等于译文好——短句指标不能替代人眼看。
3. 双语模式与纯 M1 模式的分段不同（5 条 vs 6 条），见上文复现说明。

## 待补清单（M2-PLAN 步骤 4 样本矩阵里还没做的）

- [ ] 60–120 秒课业术语/长句片段（需有明确再分发授权的音频）
- [ ] 静音、句中截断、结尾停顿、相邻片段重复场景
- [ ] 非英语真实音频（目前只用 `--language zh` 强制指定测过关卡逻辑）
- [ ] 不同工作目录、输出只读场景
- [ ] 笔记本实测（4 核/8GB、无独显）：冷启动 10 秒样本 ≤30 秒、暖启动纯翻译 100 条 ≤60 秒、峰值 RSS ≤3 GB
- [ ] README 与本地模型准备/许可说明同步（M4 打包前须定模型交付方式、复查 ffmpeg GPL 构建问题）
