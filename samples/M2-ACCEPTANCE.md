# M2 验收记录（JFK 样本 + 步骤 4 边界/长片段验收）

> 状态：步骤 4 已全部完成（4B 边界场景、4C 非英语/工作目录/只读、4D 长片段与单句样本均已实测，见对应章节；笔记本实测 2026-11-20 晚在任杰 Mac 上跑完、三项全过，见待补清单；README 已同步）。M2 剩余事项：M3 开工前先补译文质量检查与尾句检查改法（见 4D 结论与已知问题 4）。
> 验收人：主代理（Muse）亲自跑过下面每一条命令，数字均为实测；没测过的写“未测”，不估算。
> 日期：2026-11-19 初稿；2026-11-20 补 4B/4C/4D。对应提交：M2 步骤 3 完成（`subtitle_tool.py` 接入 `--bilingual`）。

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
4. 尾句检查对 ASR 自带的句号失明（2026-11-20，4D 新发现）：长片段末条 "especially in relation to this subject." 被截在句中（原文后接 "and also with respect to its general existence…"），但因 ASR 给截断句补了句号，`bilingual_subtitles.py` 的尾句判定（末条在媒体结尾 350ms 内**且**无句末标点才标 hard_cut）直接放行，全程无"可疑尾句"提示。4B 的句中截断样本是同一机制（"Vice President Nixon." 同样被补句号、同样无提示）。尾句检查不能只认标点——末条贴着媒体结尾结束、且无结尾静音时就应提示人工复核，哪怕它看着像完整句；修法留待 M3 前定（注意别对正常收尾的录音误报）。
   **已修（2026-11-21，M2 收尾补强 B；自测 87/87）**：有词时戳时改看末词结束位置——末条结尾静音 ≤300 毫秒（与 `CONTINUATION_GAP_MS` 同档）即标“可疑尾句”，不管有没有句号；无词时戳时仍沿用旧规则。实测：法拉第长片段末条现已标出（结尾静音 200 毫秒）；leading-silence 样本末条也标出（20 毫秒）。仍有盲区：切点落在停顿时 timing 看不出来——4B 句中截断样本末条距切点 780 毫秒、JFK 样本末条距结尾 1320 毫秒，两者都没标；要抓这类得判断末句本身是否完整，留待以后。

## 步骤 4B：边界场景（2026-11-20）

四个 WAV 均由 `jfk-opening.wav` 派生。`ffprobe` 逐个确认了下表时长和 16 kHz、单声道、16 位 PCM 格式。另逐样本比对了讲话片段与原录音，确认新增静音全为零、重复的两段完全相同。

在项目根目录用 `.venv/bin/python subtitle_tool.py samples/edge-cases/<文件名>.wav` 运行原文模式，再加 `--bilingual` 运行双语模式。使用本地缓存的识别模型和默认本地翻译模型，设置 `HF_HUB_OFFLINE=1`。每次单独启动 CLI，从进程启动前计时到退出。下表的时间范围为首条开始至末条结束，单位均为秒。

| 场景（文件名） | FFmpeg 派生方法 | 音频时长 | 原文模式 | 双语模式 | 发现的问题 |
| --- | --- | ---: | --- | --- | --- |
| 开头静音（`leading-silence`） | `anullsrc` 生成 5 秒静音，先用 `aformat=sample_fmts=s16` 对齐位深，再用 `concat` 接完整原音 | 35.000 | 耗时 5.443，5 条，轴合法（5.360–35.000） | 耗时 5.943，5 条，轴合法（5.360–34.980），5/5 中英成对 | 开头静音无字幕。两轮首条均比原样本的 0.340 秒推迟 5.020 秒。末句原文轮为 “as well”，双语轮为 “as one”，后者译成“象征一个结束作为一个。”。双语第 4 条显示 7.220 秒，触发时长复核。 |
| 句中截断（`truncated-mid-sentence`） | `-t 12` 保留开头 12 秒，直接硬切 | 12.000 | 耗时 4.965，2 条，轴合法（0.340–11.340） | 耗时 4.660，2 条，轴合法（0.340–11.220），2/2 中英成对 | 两轮都在 “Vice President Nixon.” 加句号，完整样本中称呼仍在继续。双语末条距切点 0.780 秒，未提示可疑尾句。 |
| 结尾停顿（`trailing-pause`） | 完整原音后用 `concat` 拼接 `anullsrc` 的 5 秒静音 | 35.000 | 耗时 7.698，4 条，轴合法（0.340–30.220），末条长 2.000 | 耗时 8.199，4 条，轴合法（0.340–30.080），4/4 中英成对，末条长 1.860 | 静音内没有新起字幕，但末条分别延入静音 0.220 和 0.080 秒。双语第 1、3 条分别长 10.520、9.520 秒，均触发时长复核。第 1 条把艾森豪威尔译成“副总统”，第 3 条出现“象征着和象征着”。 |
| 相邻重复（`repeated-segment`） | `atrim=start=5:end=10` 截取原音，`asetpts=PTS-STARTPTS` 归零，用 `asplit` 复制后 `concat` 连放两遍 | 10.000 | 耗时 4.066，2 条，轴合法（0.000–9.000），第 2 条从 5.000 开始 | 耗时 4.593，2 条，轴合法（0.000–8.680），第 2 条从 4.890 开始，2/2 中英成对 | 两遍称呼都转写出来，双语提示“相邻重复”并保留两条。双语第 2 条比拼接点早 0.110 秒，同一称呼先译“首席法官先生”，再译“首席大法官先生”。 |

8 次 CLI 均以 exit 0 退出。逐条解析 8 份 SRT，编号连续，每条起点早于终点，相邻字幕无重叠或倒退，终点均在音频范围内。空字幕和纯标点字幕均为 0。4 份双语 SRT 的 13 条字幕均有英文与实际中文译文，对应 TXT 与 SRT 文字一致。文件保存在 [edge-cases/](edge-cases/)。同名 `.srt` / `.txt` 留存原文轮结果，`.en-zh.srt` / `.en-zh.txt` 留存双语轮结果。

## 步骤 4C：非英语音频 / 工作目录 / 只读输出（2026-11-20）

法语样本取自 Jean de La Fontaine 的《Fables de La Fontaine, livre 01》，第 01 篇〈La Cigale et la Fourmi〉，朗读者 Ezwa。下载前核对了该书页面的声明“LibriVox recordings are Public Domain in the USA.”。用 curl 下载该篇 MP3，用 FFmpeg 截取 00:32.000–00:57.000。ffprobe 确认样本为 25.000 秒、16 kHz、单声道、16 位 PCM WAV。[LibriVox 书页](https://librivox.org/fables_la_fontaine_01) · [该篇 MP3](https://archive.org/download/fables_lafontaine_01_librivox/fables_01_01_lafontaine.mp3) · [验收用 WAV](edge-cases/non-english-fr.wav)

以下命令均设 `HF_HUB_OFFLINE=1`，使用工作区虚拟环境，保留默认模型设置。`P` 为工作区绝对路径，`T` 为本次临时目录 `/tmp/subtitle-4c.FABbo17q`。法语两轮均未传 `--language`，第一轮产物在第二轮开始前已移出样本目录。

| 检查项 | 实测命令 | 结果 |
| --- | --- | --- |
| 法语 · 原文 | `.venv/bin/python subtitle_tool.py samples/edge-cases/non-english-fr.wav` | exit 0，自动识别为法语（`fr`，99.1%），原文 SRT 共 5 条。逐条核对编号连续，起点早于终点，无重叠、倒退或越界，首尾为 0.000–24.720 秒。 |
| 法语 · 双语开关 | `.venv/bin/python subtitle_tool.py samples/edge-cases/non-english-fr.wav --bilingual` | exit 0，同样识别为 `fr`（99.1%）。只生成原文 SRT 和 TXT，5 条，时间轴合法（0.000–24.980 秒），双语文件 0 个。提示“原文语言代码为 fr。双语目前只支持英语转中文，本次只生成原文。”后一句说明了为什么只有原文，首句的 `fr` 对新手不如“法语”直观。 |
| 不同工作目录 | `cd "$T/cwd" && "$P/.venv/bin/python" "$P/subtitle_tool.py" "$T/input/jfk-opening.wav"` | exit 0，生成 6 条原文字幕。`jfk-opening.srt` 和 `jfk-opening.txt` 均落在 WAV 副本所在的 `$T/input/`，启动目录 `$T/cwd/` 运行前后均为空。 |
| 输出目录只读 | 在同一启动目录，对含 WAV 副本的目录执行 `chmod a-w "$T/readonly"`（实测权限 0550），再运行 `"$P/.venv/bin/python" "$P/subtitle_tool.py" "$T/readonly/jfk-opening.wav"` | exit 1，提示“无法读写文件 /tmp/subtitle-4c.FABbo17q/readonly/jfk-opening.srt。请检查可用空间和目录权限，然后重试。”提示给出了失败路径和下一步，但没有直接告诉新手可以把 WAV 移到可写文件夹。退出后目录里只有输入 WAV，残缺文件 0 个；已恢复写权限并清理。 |

四轮运行中，ONNX Runtime 均在识别阶段打印了一行英文遥测警告（`Failed to persist telemetry device ID`），随后继续识别。对照两轮法语 TXT，末条开头分别为“8 et jours”和“Lui t'es jour”；语言检测与时间轴通过，仍不能据此判断逐字转写准确。

## 步骤 4D：60–120 秒长片段（2026-11-20，主代理亲自完成）

长片段取自法拉第《蜡烛的化学史》第三讲（"PRODUCTS: WATER FROM THE COMBUSTION—NATURE OF WATER—A COMPOUND—HYDROGEN"，1861 年讲座，公共领域）。音频：LibriVox 朗读，文件 `chemicalhistorycandle_3_faraday_64kb.mp3`（全长 2322.8 秒）；原文：Wikisource 同讲全文（[Lecture III](https://en.wikisource.org/wiki/The_Chemical_History_of_a_Candle/Lecture_III)）。LibriVox 书页声明 "LibriVox recordings are Public Domain in the USA."。用 ffmpeg 从原录音 27.400 秒（一段 2.14 秒停顿之后、讲座正文开头）截取 89.700 秒，至 117.100 秒处停顿，转 16 kHz 单声道 wav，存为 `samples/long-sample/faraday-candle-lecture3.wav`。起止均为完整句边界：开头正好是讲座第一句 "I dare say you will remember…"；结尾切在句中（见已知问题 4）。

另从同一讲座截取 12.88 秒单句样本（原录音 86.52–99.40 秒，即长片段内 59.12–72.00 秒）："We will first take the condensible part and examine it, and strange to say we find that that part of the product is just water, nothing but water."，存为 `samples/long-sample/faraday-one-sentence.wav`。步骤 4 矩阵里的"10 秒完整句"一项以此样本覆盖，实际 12.88 秒（法拉第的句子偏长，找不到恰好 10 秒的完整单句）。

以下命令均设 `HF_HUB_OFFLINE=1`，用工作区虚拟环境与默认本地模型。双语轮用 Python `resource` 模块测子进程峰值 RSS（两次运行取第二次的 453 MiB；第一次未留存完整输出，只记了复核项）。

| 检查项 | 实测命令 | 结果 |
| --- | --- | --- |
| 长片段 · 原文 | `subtitle_tool.py /tmp/long-orig.wav`（长片段副本） | exit 0，约 12.9 秒；自动识别 `en`（99.5%）；15 条，0.000–89.700 秒，时间轴合法。逐句对照 Wikisource 原文：转写基本忠实，仅两处存疑——"went upward"（原文 "upwards"，可能是朗读者原话）与 "condensible / incondensable"（原文 "condensable / incondensable"，可能是朗读者读音）；其余 15 条与原文逐词一致。 |
| 长片段 · 双语 | `subtitle_tool.py /tmp/long-bi.wav --bilingual`（同内容副本；另重跑一轮 `--force` 核对） | exit 0；墙钟 14.4 秒；峰值子进程 RSS 453 MiB；15 条双语 cue，中英成对，时间轴合法。两轮双语输出逐字节一致。CLI 汇总"复核 9 项，提示 8 项"：6 项拆分回退（字幕 5/6/7/9/11/12）+ 3 项停留超 7 秒（字幕 7/11/12）。 |
| 长片段 · 译文抽查 | 对照 Wikisource 原文逐条人眼核对 | 15 条里至少 4 处错译**未被任何复核项指出**（见下）。复核密度：15 条中有 6 条触发拆分回退、3 条超长，学生要处理的复核项仍偏多。 |
| 单句样本 · 双语 | `subtitle_tool.py /tmp/one.wav --bilingual`（12.88 秒副本） | exit 0；2 条双语 cue；"复核 2 项，提示 1 项"（字幕 2 拆分回退 + 停留超长）。译文仍有 1 处错译未被指出（见下）。 |

### 长片段里复核没抓到的错译（对照原文逐条核对）

1. **"products" → "产品"（字幕 2、9、12）**：讲座里的 products 是蜡烛燃烧的"产物"，却译成"蜡烛上的产品""这部分产品"——学生抄进笔记会完全误解。术语表里没有 products，模型自由发挥了。
2. **"general current" → "一般水流 / 上升的水流"（字幕 6、8）**：current 在这里是上升气流，译成"水流"是望文生义；字幕 8 的"在上升的水流中"读着通顺、意思全错。
3. **"incondensable" → "不可调和的"（字幕 10）**：应为"不可凝结的"；"不可调和"是另一个意思。同一句里的 "condensible" 译对了（"可凝结的"），反衬出这处是模型猜错。
4. **单句样本 "nothing but water" → "什么都没有,只是水"（字幕 2）**：应为"只有水"；"什么都没有"是反义方向的错译，且该字幕只有拆分回退和时长提示，没有翻译质量提示。
5. 另有小毛病：字幕 1 "我敢说,你会记得 当我们分开时"逗号后多空格（模型自带空格，#5 修的是中文标点前的空格，这处是英文逗号后的空格混进中文句）；字幕 9 "冷汤匙"（cold spoon 直译，中文习惯说"凉调羹/冷的勺子"）。

### 结论

长片段跑通了：90 秒音频 14.4 秒出双语字幕、峰值 453 MiB，速度和内存都在门槛内；转写本身对照原文基本忠实。但**翻译质量是 M2 目前最大的短板**：15 条里 4 处实质错译全都没进复核报告——复核项只管"拆不开、放不下"，不管"译错了"。学生对照着原文看，一眼就能发现"水流""不可调和"这种错，比漏翻更伤信任。下一步（M3 前）必须补"译文质量检查"：至少把 products/current 这类讲座高频多义词、否定词（nothing but / in- 前缀）纳入术语核对，否则复核报告会给人"9 项复核都处理完就没问题了"的假安全感。

## 待补清单（M2-PLAN 步骤 4 样本矩阵里还没做的）

- [ ] 60–120 秒课业术语/长句片段（需有明确再分发授权的音频）
- [x] 60–120 秒长片段（法拉第第三讲 89.7 秒，公共领域；科普讲座、不是真实网课，课业术语覆盖仍有限，见步骤 4D）
- [x] 10 秒完整句（法拉第单句 12.88 秒，见步骤 4D）
- [x] 静音、句中截断、结尾停顿、相邻片段重复场景（已实测，问题见步骤 4B）
- [x] 非英语真实音频（法语朗读，两轮均自动识别；双语开关仅输出原文，见步骤 4C）
- [x] 不同工作目录、输出只读场景（分别以 exit 0、exit 1 退出，输出位置与残留检查见步骤 4C）
- [x] 笔记本实测（2026-11-20 晚，任杰本人 Mac：Apple M5、10 核、16 GB、macOS 27.0.1，配置高于 4 核/8GB 目标线）：冷启动 10 秒样本 2.33 秒（线 30 秒）、双语 10 秒样本 3.15 秒、暖启动纯翻译 100 条 2.86 秒（线 60 秒）、峰值 RSS 最高 649 MiB（线 3 GB），三项全过且余量很大；峰值内存不足 1 GB，8 GB 机器内存侧无压力。结果文件由用户回传，存 `samples/laptop-test-result-2026-11-20.txt`
- [ ] README 与本地模型准备/许可说明同步（M4 打包前须定模型交付方式、复查 ffmpeg GPL 构建问题）
