# M2 步骤 2A · 英中字幕术语处理

2026-11-18 · 决定采用小术语表、译后校验和英文回退。看英语网课的学生需要能照着字幕抄笔记。像“统计上并不重要”这样的句子读得顺，却容易把统计检验的结论抄错。

## GitHub 调研

| 项目 | 文档记录的做法与本项目的取舍 |
| --- | --- |
| OPUS-MT / CTranslate2 | OPUS-MT 服务和 CT2 的 Marian/OPUS 指南未记录可直接传入英中术语表的入口。CT2 的硬前缀要求指定词出现在译文开头，软前缀施加的是前缀偏置，均无法作为任意句中位置的术语约束。程序均为 MIT；现用原生英中权重按步骤 1 已核实的包内 CC-BY-4.0 署名。沿用现有引擎。 [OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT) · [CT2 指南](https://github.com/OpenNMT/CTranslate2/blob/master/docs/guides/opus_mt.md) · [CT2 解码](https://github.com/OpenNMT/CTranslate2/blob/master/docs/decoding.md) · [CT2 许可](https://github.com/OpenNMT/CTranslate2/blob/master/LICENSE) |
| OPUS-CAT | 最接近的离线先例。项目有术语注入，作者的系统说明记录了软约束和需要配套训练数据的术语处理。现用 OPUS 权重能否实现这些行为须另行验证。项目代码为 MIT。借鉴按源词传递对应目标术语的做法，沿用现有权重。 [项目说明](https://github.com/Helsinki-NLP/OPUS-CAT) · [作者的术语系统说明](https://aclanthology.org/2023.wmt-1.83/) · [许可证](https://github.com/Helsinki-NLP/OPUS-CAT/blob/master/LICENSE) |
| Argos Translate | README 介绍本地语言包和 Python 翻译入口，设置文档未列供调用者传入的 glossary 机制。代码 MIT，英语到中文的具体模型包许可仍按 M2 计划待核验。保留为引擎候选。 [项目说明](https://github.com/argosopentech/argos-translate) · [设置](https://github.com/argosopentech/argos-translate/blob/master/docs/source/settings.rst) · [许可证](https://github.com/argosopentech/argos-translate/blob/master/LICENSE) |
| Buzz | 查看器文档确认有翻译视图、搜索、字幕导出和片段边界编辑，未说明术语表或术语强制。代码 MIT。借鉴让用户容易按原词回查的体验。 [查看器](https://github.com/chidiwilliams/buzz/blob/main/docs/docs/usage/6_transcription_viewer.md) · [项目与许可证](https://github.com/chidiwilliams/buzz) |
| faster-whisper | 发布文档记录了 `hotwords`，可在识别阶段提示英文词。中文术语由后续翻译层负责。代码 MIT，本步沿用现有 ASR。 [发布说明](https://github.com/SYSTRAN/faster-whisper/releases) · [项目与许可证](https://github.com/SYSTRAN/faster-whisper) |
| Weblate | 文档已有按源词查推荐目标词、禁用误译和可选译后检查。借鉴这三个校验思路。项目标注 GPL-3.0，本项目自行实现，不引入其代码或词表。 [术语表文档](https://github.com/WeblateOrg/weblate/blob/main/docs/user/glossary.rst) · [项目与许可证](https://github.com/WeblateOrg/weblate) |

## 方案比较

| 方案 | 对网课字幕的影响 |
| --- | --- |
| A · 前置替换或译后覆盖 | 占位符可能被模型吞掉、复制或移位。只在中文侧全局替换也容易误伤普通词义。译后覆盖仅适合可定位且已核验的替换。 |
| B · 保留译文并标注可疑项 | 改动小，可辅助复核。学生如果继续读到“统计上并不重要”，仍可能把可疑译文当结论；靠译文流畅度也找不到这类错误。 |
| **C · 小表兜住常见词，失败时保留英文并加注** | **采用。** 从英文命中出发逐条核对中文。已核验的译法直接给学生，无法安全修正时停在原文和短注。可复用现有模型与接口，代价是小表之外的覆盖有限，少量字幕只有原文可依赖。 |

## 双语流程与失败处理

1. **翻译前查英文。** 在 `bilingual_subtitles.py` 确定自然翻译单元后做词表匹配，保留命中原文、位置和次数。匹配副本忽略大小写、合并空白，统一 Unicode 连字符变体为 ASCII 连字符。按完整英文词边界匹配（字母、数字和下划线是词内字符），重叠取最长，例如 `stochastic gradient descent` 优先于 `gradient descent`。只认表中的原词和显式变体，不猜词干或拼写。不在术语中间拆 cue。邻接 ASR 片段里的词只有在同一自然句、可可靠合并时才跨片段匹配。
2. **模型照常翻原句。** 沿用 `LocalTranslator.translate(list[tuple[str, str]]) -> list[tuple[str, str]]`，传原英文和稳定翻译单元 ID，按同 ID 取回简体中文。词表、命中记录、修正和提示都由双语层持有。现有输入、返回类型与错误契约保持原样。
3. **译后按英文命中核对。** 检查是否出现对应推荐译词或显式认可的变体，反查已知误译。同一术语每出现一次都要有可解释的对应处；一个中文术语出现两次、只出现一次、跑到另一个概念的槽位，都不能只靠字符串命中判通过。阶段 2 允许的自动覆盖先限定为下表已复核的整单元对，要求原英文和原译文都匹配；其他场景若无法确定对应关系就回退。禁止对“重要”“任务”等普通词做全文替换。修正或接受前，还须检查受影响句子的主语、比较方向、数字/单位和否定，尤其是 `not`、`not always`、`no`、`must not` 的作用范围。正确术语本身只能证明词面出现。无法确认这句的关键信息时走回退。
4. **兜不住就把疑点留给学生。** 已识别的待核查词、漏译、误译、多次出现无法配对或术语所在句的否定不明时，英文行照常保留。若问题仅在术语且能可靠定位中英文片段，可以在中文行保留该英文词并加 `（术语待核对）`；无法定位、句意或否定不可靠时，中文行用最短的 `（术语待核对，见英文）`，整句以英文为准。TXT 同步采用同一对照结果。按 cue ID、起止时间、原词和原因记录复核项，避免在播放器上堆注释。无词表命中的普通句照常翻译；表外术语只有在命中待核查清单或经人工听验指出时才能触发此兜底。ASR 把术语听成完全不同的词、或上下文不足时，自动检查可能漏报，验收需看原课件或听原音。**（2026-11-29 v1.1 步骤 1 已实现片段回退：仅当全部问题都是可定位的已知误译、误译在译文中恰好出现一次、且不在已知复合词（如 `副产品`）里时，才做 inline 替换；替换后仍跑否定/数字/比较检查，不通过则整句回退。2026-12-02 v1.1 步骤 2：`senses` 词义未定也纳入片段回退——恰好一个词义的中文渲染在译文中恰好出现一次时，把那一处换成英文原词加注，其余中文保留；无渲染、多个渲染同现、同一渲染出现两次时仍整句回退。`nothing but`、多术语复句仍整句回退。验收见 samples/V1.1-STEP1-ACCEPTANCE.md（法拉第长片段整句回英文 8→4 条）与 samples/V1.1-STEP2-ACCEPTANCE.md（术语导致的整句回退 4→2 条，剩 cue 7 多术语复句与 cue 12 `nothing but`；含尾句在内整句回英文的 cue 共 3 条）。）**
5. **校验保护最终输出。** 在写 SRT/TXT 前，按最终 cue 再核对术语和英中对应。缺词表、JSON 损坏、字段无效或重复词键，双语步骤明确报错并保留原文结果。翻译引擎失败继续走 M2 的失败处理，不能把残缺文件发布为成功。

| 已复核的整单元覆盖（步骤 1 录得的原译） | 推荐中文字幕 |
| --- | --- |
| `Gradient descent minimizes the loss function.` → “渐渐下降会最小化损失功能。” | 梯度下降使损失函数最小化。 |
| `The result is not statistically significant.` → “结果在统计上并不重要。” | 结果在统计学上不显著。 |
| `Water is one of the products of combustion.` → “水是燃烧的产品之一。” | 水是燃烧的产物之一。 |

## 词表文件与读取约定

读取同目录 UTF-8 `glossary.json`。顶层 `version` 为整数，目前是 1；`terms` 为生效条目数组，`pending_review` 是末尾的仅提示清单。

- 生效条目必填 `en`（英文术语）、`zh`（推荐简体中文）、`note`（给维护者的备注或来源）。可选 `aliases`（英文变体）、`accepted_zh`（复核认可的其他中文词面）、`known_bad_zh`（已知误译的诊断线索）、`requires_any`（判定词义的英文线索），均为非空字符串组成的数组，缺省为空数组。备注不参与规则。
- 有 `requires_any` 的条目仅在同一翻译单元中至少出现一条线索时生效，线索按英文完整词或短语匹配，不得与该条待判定术语重叠。缺少线索时跳过该条，由同句待核查匹配或人工复核判定。已知误译只在源术语命中时参与检查。
- `pending_review` 条目必填 `en` 和 `note`，可选 `requires_any`。与生效条目一同按最长匹配取舍，也遵循同句线索要求。它们不提供中文目标词，不进入替换。规范化后英文原词和别名不得指向不同条目。表中的中文译名是本项目短字幕用词，教材仅作术语参考。
- 版本 1 的待核查条目也可带非空 `senses` 数组。每个候选词义必填非空 `requires_any` 和 `zh`，可选 `accepted_zh`、`known_bad_zh`。同一英文只登记一次。恰好一组线索命中时按该义核对译文；零组或多组命中时仍按父条目待核查。拆分前后须命中相同词义。

## 步骤 2 验收

- 用 SELF_TEST 的课业句和上表两条现成错译验证。两条错译须得到推荐中文字幕，特别要人工核对“统计学上不显著”、0.05、5 伏上限和“不总能”。测试肯定、否定、同句多术语、重复术语、跨 ASR 片段及 `assignment operator` 等异义反例。只含普通 `important` 的句子不得被术语规则改动。
- 词表覆盖且可确认词义的术语须译对，任何未修正的表内误译都判失败。故意制造漏译或错位时，必须看到约定的英文和短注，并能从复核提示找到对应时间点。回退是失败保护，不能拿来抵达正确率门槛。
- 取一段真实英语网课，实际加载 SRT，看学生能否认出术语、看清否定、快速回听待核对处。检查英文在上、中文在下、注释不挤掉课件。以上是下一阶段验收要求；本步记录方案和自测依据。

## 步骤 A · 法拉第讲座中的词义与否定

| 英文 | 核对依据 |
| --- | --- |
| `products` | 在同一翻译单元找到反应、燃烧、蜡烛等线索时，核对“产物／生成物”，“产品”触发复核。商品句和缺乏线索的片段照常翻译。 |
| `current` | 电路、导线等指向电流，空气、风指向气流，水、河流等指向水流。单说 `flow` 或 `stream` 仍可能指不同介质。单说蜡烛或上升也不足以断定气流。 |
| `nothing but` | 核对“只不过是／只有”等限定结构。原文说 `nothing but water` 时要核对限定的是水。“除了水之外，什么都不是”保留了水；单说“什么都不是”丢了它。不能确认时，中文行显示 `nothing but（术语待核对，见英文）`，报告以现有“译文待核对”类别给出“可疑译文”的复核原因。其他宾语只检查限定结构，宾语本身仍需对照原文。 |
| `incondensable` | 冷勺实验里指“不可冷凝的／不能冷凝的”。“不可调和”触发复核。英文留档中同处的 `incondensible` 也按此核对。 |
| `insoluble`、`invisible` | 前者只收物质“不溶”的用法，后者收“看不见／不可见”等译法。命中的译名可以自带“不”，译名以外的否定仍须核对，如“并非看不见”。[剑桥词典 insoluble](https://dictionary.cambridge.org/dictionary/english-chinese-simplified/insoluble) · [剑桥词典 invisible](https://dictionary.cambridge.org/dictionary/english-chinese-simplified/invisible) |

本步借鉴 Weblate 按英文命中查推荐译名、单列禁用译名的做法。法拉第样本额外要求核对禁用词所在的结构，否则“除了水，什么都没有”也会被误报。匹配规则在本项目实现，未引入 GPL 代码或外部词表。[Weblate 术语表](https://github.com/WeblateOrg/weblate/blob/main/docs/user/glossary.rst) · [Weblate 译后检查](https://github.com/WeblateOrg/weblate/blob/main/docs/user/checks.rst)
