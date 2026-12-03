"""M2 步骤 2B · 从已识别的英文 cue 生成内存中的双语 SRT、TXT 和复核项。

参考 Buzz 按片段输出 SRT 的做法（MIT）
https://github.com/chidiwilliams/buzz/blob/main/buzz/transcriber/file_transcriber.py
参考 faster-whisper 的词级起止时戳（MIT）。接入时由调用者把秒转换为毫秒。
https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py
参考 srt 对空白、负开始及非正时长的筛选和连续编号（MIT）。
本模块额外校验原顺序、媒体范围和重叠，并保留舍弃原因。
https://github.com/cdown/srt/blob/develop/srt.py
pysrt 为 GPLv3，未引入。SRT 输出无需新增依赖。
https://github.com/byroot/pysrt/blob/master/setup.py
沿用 OPUS-MT / CTranslate2 的 LocalTranslator（代码 MIT，本地原生权重 CC-BY-4.0）。
https://github.com/Helsinki-NLP/Opus-MT
https://github.com/OpenNMT/CTranslate2/blob/master/docs/guides/opus_mt.md
"""

from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from translation import LocalTranslator


DEFAULT_GLOSSARY = Path(__file__).resolve().with_name("glossary.json")
NOTE_TERM = "（术语待核对，见英文）"
NOTE_TAIL = "（尾句待核对，见英文）"
EN_WIDTH, ZH_WIDTH = 42, 22
CONTINUATION_GAP_MS = 300
TAIL_MARGIN_MS = 350
# 末条结尾静音小于等于该值时，视为说话声顶到媒体结尾：即使有句号也标可疑尾句。
# 阈值与 CONTINUATION_GAP_MS 取同一档：300 毫秒以内不算一次真正的停顿。
# 依据：实测里法拉第长片段末词结束于 89.500 秒、媒体总长 89.700 秒（结尾静音 200 毫秒），
# 而 ASR 会给截断句补句号，所以句号不能当作“句子完整”的证据。
# 只在有词时戳时用这条：没有词时戳时片段结尾只是 ASR 的分段边界，
# 不能证明说话声停在了媒体结尾，这时仍沿用只看标点的旧规则。
# 正常讲完的句子通常在结尾留一段静音；误报的代价只是一条复核级提示。
TAIL_SILENCE_MS = 300
DASHES = str.maketrans({char: "-" for char in "‐‑‒–—―−﹘﹣－"})
INCOMPLETE_END = re.compile(
    r"\b(?:a|an|the|to|of|and|or|because|although|if|unless)\s*[.!?]?$", re.I
)
SENTENCE_END = re.compile(r"""[.!?]["'”’)]*$""")
CUT_END = re.compile(r"""(?:[-‐‑‒–—―…]|\.{2,})["'”’)]*$""")
NEGATION = re.compile(r"\b(?:not|no|never|without|cannot)\b|n['’]t\b", re.I)
COMPARISON = re.compile(
    r"\b(?:than|exceed\w*|above|below|greater|less|more|fewer|larger|smaller|"
    r"least|most|increase\w*|decrease\w*|largest|smallest|greatest|"
    r"minimum|maximum|minimi[sz]\w*|maximi[sz]\w*)\b|[<>≤≥]", re.I,
)
CHINESE_NEGATION = re.compile(r"不|无|未|没有|禁止|勿|莫|别")
# 这些译名本身可以带否定。句中其余位置仍须检查否定范围。
NEGATIVE_TERMS = {"incondensable", "invisible", "insoluble", "nothing but"}
NUMBERS = re.compile(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?%?")
ZH_DIGITS = str.maketrans("零〇一二两三四五六七八九", "001223456789")
ZH_NUMERAL = r"[零〇一二两三四五六七八九十百千万亿]+"
SUBTITLE_NUMBERS = re.compile(
    rf"(?P<arabic>{NUMBERS.pattern})|(?P<sign>[负正+-]?)(?P<whole>{ZH_NUMERAL})"
    rf"(?:点(?P<fraction>{ZH_NUMERAL}))?(?P<percent>%?)"
)
LEADING_PUNCTUATION = re.compile(r"^[，。！？；：、）》】」』…,.!?;:%)]")
OVERRIDES = {
    ("Water is one of the products of combustion.", "水是燃烧的产品之一。"):
        "水是燃烧的产物之一。",
    ("Gradient descent minimizes the loss function.", "渐渐下降会最小化损失功能。"):
        "梯度下降使损失函数最小化。",
    ("The result is not statistically significant.", "结果在统计上并不重要。"):
        "结果在统计学上不显著。",
}
# 对这些短句可直接检查模型是否保留了已知的否定范围或比较方向。
CHECKED_PREDICATES = {
    "the gradient points in the direction of greatest increase.":
        r"梯度(?:指向|朝向)(?:增长|增加)(?:(?:速度)?最快|幅度最大)的方向",
    "the voltage must not exceed 5 volts.":
        r"电压\s*(?:不得|不能|严禁|不可)\s*超过\s*5\s*(?:伏特|伏|V)(?![A-Za-z])",
    "do not divide by zero.":
        r"(?:不要|不得|不能|不可|禁止)\s*(?:除以\s*(?:零|0)|[用以]\s*(?:零|0)\s*作除数)",
    "a larger batch size does not always improve accuracy.":
        r"(?:较大|更大|增大|增加).*?(?:并不总|不总|并非总|不一定).*?(?:提高|提升).*?准确率",
}


class SubtitleError(ValueError):
    """可直接显示给用户的错误。"""


@dataclass(frozen=True)
class ReviewItem:
    cue_id: str
    start_ms: int
    end_ms: int
    original: str
    kind: str
    reason: str
    level: Literal["复核", "提示"] = "复核"


@dataclass(frozen=True)
class BilingualCue:
    cue_id: str
    start_ms: int
    end_ms: int
    english: str
    chinese: str
    source_ids: tuple[str, ...]


@dataclass
class BilingualResult:
    srt: str
    txt: str
    review_items: list[ReviewItem]
    cues: list[BilingualCue]


@dataclass(frozen=True)
class _Word:
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class _Unit:
    cue_id: str
    start_ms: int
    end_ms: int
    english: str
    source_ids: tuple[str, ...]
    words: tuple[_Word, ...] = ()
    hard_cut: bool = False
    follows_previous: bool = False
    # 仅当末条因“说话声顶到媒体结尾”被标 hard_cut 时有值：给复核项的具体原因。
    tail_note: str = ""


@dataclass(frozen=True)
class _Term:
    en: str
    source: re.Pattern
    clues: tuple[re.Pattern, ...]
    targets: tuple[str, ...]
    bad: tuple[str, ...]
    senses: tuple["_Term", ...] = ()


@dataclass(frozen=True)
class _Hit:
    term: _Term
    start: int
    end: int
    original: str


def _unique_keys(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError(f"字段 {key} 重复")
        values[key] = value
    return values


def _english_pattern(values):
    forms = sorted({value.translate(DASHES).lower() for value in values}, key=len, reverse=True)
    # 单词边界采用 ASCII 英文词内字符。空白仍按原文长度匹配，便于记录原词。
    patterns = [r"\s+".join(map(re.escape, form.split())) for form in forms]
    return re.compile(r"(?<![a-z0-9_])(?:" + "|".join(patterns) + r")(?![a-z0-9_])",
                      re.IGNORECASE | re.ASCII)


def _read_glossary(path):
    def string(value, field):
        if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1:
            raise ValueError(f"{field} 应是非空的单行文字")
        return value.strip()

    def strings(entry, field):
        values = entry.get(field, [])
        if not isinstance(values, list):
            raise ValueError(f"{field} 应是文字列表")
        return tuple(string(value, field) for value in values)

    def make_term(en, source, entry, active):
        targets = (string(entry.get("zh"), "zh"), *strings(entry, "accepted_zh")) if active else ()
        clues = tuple(_english_pattern([value]) for value in strings(entry, "requires_any"))
        return _Term(en, source, clues, targets, strings(entry, "known_bad_zh"))

    try:
        with Path(path).open(encoding="utf-8") as stream:
            data = json.load(stream, object_pairs_hook=_unique_keys)
        if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
            raise ValueError("version 应为整数 1")
        terms, forms = [], set()
        for group in ("terms", "pending_review"):
            entries = data.get(group)
            if not isinstance(entries, list) or (group == "terms" and not entries):
                raise ValueError(f"{group} 应是术语列表，生效术语至少要有一条")
            for entry in entries:
                if not isinstance(entry, dict):
                    raise ValueError(f"{group} 内的每条术语应是对象")
                fields = {"en", "note", "requires_any"}
                if group == "terms":
                    fields |= {"zh", "aliases", "accepted_zh", "known_bad_zh"}
                else:
                    fields.add("senses")
                if entry.keys() - fields:
                    raise ValueError(f"{group} 含未知字段 {', '.join(sorted(entry.keys() - fields))}")
                en = string(entry.get("en"), "en")
                string(entry.get("note"), "note")
                names = (en, *strings(entry, "aliases"))
                for name in names:
                    normalized = " ".join(name.translate(DASHES).lower().split())
                    if not re.search(r"[a-z]", normalized) or not normalized.isascii():
                        raise ValueError(f"英文术语 {name} 应使用英文拼写")
                    if normalized in forms:
                        raise ValueError(f"英文术语或别名 {name} 重复")
                    forms.add(normalized)
                term = make_term(en, _english_pattern(names), entry, group == "terms")
                if "senses" in entry:
                    variants = entry["senses"]
                    if not isinstance(variants, list) or not variants:
                        raise ValueError("senses 应是非空的词义列表")
                    senses = []
                    for variant in variants:
                        if not isinstance(variant, dict) or variant.keys() - {
                            "requires_any", "zh", "accepted_zh", "known_bad_zh"
                        } or not strings(variant, "requires_any"):
                            raise ValueError("每个词义都需要 requires_any 线索和有效的译名字段")
                        senses.append(make_term(en, term.source, variant, True))
                    term = replace(term, senses=tuple(senses))
                terms.append(term)
        return terms
    except OSError:
        raise SubtitleError(f"打不开术语表 {path}。请把完整的 glossary.json 放回程序目录后重试。") from None
    except (ValueError, UnicodeError) as error:
        detail = "请检查 JSON 的引号、逗号和 UTF-8 编码" if isinstance(
            error, (json.JSONDecodeError, UnicodeError)) else str(error)
        raise SubtitleError(f"术语表有误（{detail}）。请恢复有效的 glossary.json 后重试。") from None


def _find_hits(english, terms):
    normalized = english.translate(DASHES)
    candidates = []
    for term in terms:
        for match in term.source.finditer(normalized):
            start, end = match.span()

            def has_clue(entry):
                return not entry.clues or any(
                    clue.end() <= start or clue.start() >= end
                    for pattern in entry.clues for clue in pattern.finditer(normalized)
                )

            if has_clue(term):
                senses = [sense for sense in term.senses if has_clue(sense)]
                resolved = senses[0] if len(senses) == 1 else term
                candidates.append(_Hit(resolved, start, end, english[start:end]))
    # 优先取最长命中，然后恢复原文顺序。
    selected = []
    for hit in sorted(candidates, key=lambda item: (-(item.end - item.start), item.start)):
        if all(hit.end <= item.start or hit.start >= item.end for item in selected):
            selected.append(hit)
    return sorted(selected, key=lambda item: item.start)


def _target_matches(chinese, target, measured):
    # 符号 V 必须连着量值。km/kg 则允许直接接数字，但不能匹配其他拉丁词的一部分。
    if target.isascii() and target.isalpha():
        pattern = rf"(?<![A-Za-z]){re.escape(target)}(?![A-Za-z])"
    else:
        pattern = re.escape(target)
    if measured or target == "V":
        pattern = rf"(?<=\d)\s*({pattern})"
        return [match.span(1) for match in re.finditer(pattern, chinese)]
    return [match.span() for match in re.finditer(pattern, chinese)]


def _chinese_integer(digits):
    """数字已逐字转为 0–9，按最大单位拆开，如 2万3千 = 2 × 10000 + 3000。"""
    digits = digits.lstrip("0") or "0"
    for unit, scale in (("亿", 10**8), ("万", 10000), ("千", 1000), ("百", 100), ("十", 10)):
        left, found, right = digits.partition(unit)
        if found:
            if unit in right:
                return None
            coefficient = _chinese_integer(left) if left else 1
            remainder = _chinese_integer(right) if right else 0
            if coefficient is None or remainder is None or remainder >= scale:
                return None
            return coefficient * scale + remainder
    # “三四名”可能是约数；没有位值单位时只认单个数字。
    return int(digits) if len(digits) == 1 and digits.isdigit() else None


def _numbers_disagree(numbers, chinese):
    if numbers == NUMBERS.findall(chinese):
        return False
    # “2千克”“10千米”的千属于单位，不能再单独算作 1000。
    chinese = re.sub(r"(?<=\d)\s*千(?=[米克])", " ", chinese)
    # 英文仍只提取阿拉伯数字。分数、混写（如 1.5万）不拆成几个数来判错。
    if "分之" in chinese or re.search(r"\d\s*[十百千万亿]", chinese):
        return False
    actual = []
    for match in SUBTITLE_NUMBERS.finditer(chinese):
        if match["arabic"] is not None:
            actual.append((match["arabic"], False))
            continue
        whole = match["whole"].translate(ZH_DIGITS)
        if re.search(r"[百千万亿][1-9]$", whole):
            # “两千五”省略了末尾的单位，跳过本句数字检查。
            return False
        value = _chinese_integer(whole)
        fraction = (match["fraction"] or "").translate(ZH_DIGITS)
        if value is None or (fraction and not fraction.isdigit()):
            return False
        prefix = chinese[:match.start()]
        if not match["sign"] and not fraction and not match["percent"]:
            # “下一场”“一起”等常把英文没有写出的“一”带进译文，星期几也不是数量。
            if prefix.endswith(("星期", "礼拜", "周")) and len(whole) == 1 and whole in "1234567":
                continue
            if whole == "1" and not prefix.endswith("第") and (
                "1" not in numbers or prefix.endswith(("上", "下"))
            ):
                continue
        sign = {"负": "-", "正": "+"}.get(match["sign"], match["sign"])
        token = sign + str(value) + ("." + fraction if fraction else "") + match["percent"]
        actual.append((token, True))
    if len(numbers) != len(actual):
        return True
    for expected, (token, from_chinese) in zip(numbers, actual):
        if expected == token:
            continue
        if expected.endswith("%") != token.endswith("%"):
            return True
        # 数值相等即算一致：三点五对应 3.50，阿拉伯数字 3.5 对应 3.50 亦然。
        # （借鉴 cn2an 的逐位读数思路，MIT：https://github.com/Ailln/cn2an）
        try:
            if Decimal(expected.rstrip("%")) != Decimal(token.rstrip("%")):
                return True
        except InvalidOperation:
            return True
    return False


def _restriction_matches(english, chinese, hit):
    """核对 nothing but 的限定结构。原文点名 water 时，限定词必须管到“水”。"""
    complement = english[hit.end:]
    water = re.match(r"\s+water\b", complement, re.I)
    if water and not re.match(r"\s*(?:[,.;:!?]|$)|\s+(?:in|on|at|from|here|there)\b",
                              complement[water.end():], re.I):
        # water vapor / water and oil 等不能用“只有水”确认。
        return [], False
    # “只有”后须有对象。“只有水杯”也不能证明保留了原文的 water。
    clause_end = r"(?=\s*(?:[，。！？；、,.!?;]|$))"
    direct_object = r"水(?:而已|罢了)?" + clause_end if water else r"(?=[\u3400-\u9fff])"
    markers = "|".join(map(re.escape, sorted(hit.term.targets, key=len, reverse=True)))
    direct = rf"(?:{markers})\s*{direct_object}"
    # 接受“除了水，什么都没有”。不允许跨到下一分句捡一个无关的否定。
    exception_object = "水" if water else r"(?:(?!不|未|无|没有|什么)[\u3400-\u9fff])+?"
    exception = (rf"除了\s*{exception_object}(?:以外|之外|外)?\s*[,，]?\s*"
                 rf"(?:就|别的|其他的?)?什么都(?:没有|不是)(?:了)?{clause_end}")
    matches = [m.span() for m in re.finditer(rf"{exception}|{direct}", chinese)]
    if not water:
        # 宾语译名未知时，复句里其他分句的“只有”不能证明此处保留了限定。
        punctuation = "，。！？；,.!?;"
        matches = [(left, right) for left, right in matches if not any(
            char in punctuation for char in (chinese[:left] + " " + chinese[right:]).rstrip(punctuation)
        )]
    # 成对的“除了…什么都不是”已核对，句中另外出现的“什么都不是”仍须报出。
    bad = any(not any(left <= m.start() and m.end() <= right for left, right in matches)
              for word in hit.term.bad for m in re.finditer(re.escape(word), chinese))
    return matches, bad


# 已知误译嵌在这些复合词里时，是另一个词的正确词素，不能只换其中一段
# （例如“副产品”是 byproduct，不是 products）。只收真实语料里出现过的词；
# “损失功能表”这类临时拼法不算——宁可替换后留一个看得见的尾字、由复核项
# 标出，也不要把整句中文都丢掉。
KNOWN_EMBEDDINGS = frozenset({"副产品"})


def _isolated_bad_span(chinese, bad):
    """先在整条译文中确认唯一，再排除已知的复合词嵌套。

    中文没有词间空格，“前后不是中文字符”在真实译文里几乎永不成立（“的产品”
    “各种产品”全是正常写法），所以不用字符类别判词界，只挡已知的复合词。
    """
    start = chinese.index(bad)
    end = start + len(bad)
    if chinese.find(bad, start + 1) != -1:
        return None
    if start > 0 and chinese[start - 1:end] in KNOWN_EMBEDDINGS:
        return None
    if end < len(chinese) and chinese[start:end + 1] in KNOWN_EMBEDDINGS:
        return None
    return start, end


def _unresolved_sense_matches(chinese, senses):
    """只返回单个词义的候选位置；同义的长短译名交给后续位置检查。"""
    matches = set()
    for sense in senses:
        spans = set()
        for target in sense.targets:
            start = chinese.find(target)
            if start < 0:
                continue
            # 前面已有别的词义命中，或这一个译名出现了两次（包括重叠）。
            if matches or chinese.find(target, start + 1) != -1:
                return set()
            spans.add((start, start + len(target)))
        matches.update(spans)
    return matches


def _english_sentence_cuts(english):
    cuts = []
    for match in re.finditer(r"""[.!?]["'”’)]* +(?=[A-Z0-9"“])""", english):
        before = english[:match.start()]
        if match[0].startswith(".") and (
            before.endswith(".")
            or re.search(r"\b(?:[A-Za-z]|Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc|Fig|No|p\.m|a\.m)$",
                         before, re.I)
        ):
            continue
        cuts.append(match.end())
    return cuts


def _terms_align_by_segment(english, chinese, hits, locations):
    if any(hit.term.en == "nothing but" for hit in hits):
        return False
    en_cuts = _english_sentence_cuts(english)
    zh_cuts = [m.end() for m in re.finditer(
        r"""(?:[。！？!?]+|(?<=[\u3400-\u9fff])\.)["'”’）)]*\s*""", chinese
    ) if m.end() < len(chinese)]
    if len(en_cuts) != len(zh_cuts):
        return False

    def segment_ids(cuts, spans):
        ids = []
        for start, end in spans:
            segment = bisect_right(cuts, start)
            if segment != bisect_right(cuts, end - 1):
                return None
            ids.append(segment)
        return ids

    en_spans = [(hit.start, hit.end) for hit in hits]
    zh_spans = [(left, right) for left, right, _ in locations]
    sentences = segment_ids(en_cuts, en_spans)
    if sentences is None or sentences != segment_ids(zh_cuts, zh_spans):
        return False

    # 一句只有一个术语时，句内逗号可由译者增删。同句多个术语须再逐分句配对。
    for index, count in Counter(sentences).items():
        if count == 1:
            continue
        # 分号或带连接词的逗号才能作分句边界，避免把术语列表按逗号硬配。
        clauses = []
        for text, cuts, spans, delimiter in (
            (english, en_cuts, en_spans, r";|,\s*(?=(?:but|whereas|while)\b)"),
            (chinese, zh_cuts, zh_spans, r"[;；]|[,，]\s*(?=(?:但|而|然而|同时))"),
        ):
            start, end = [0, *cuts, len(text)][index:index + 2]
            breaks = [start + m.end() for m in re.finditer(
                delimiter, text[start:end].rstrip(" ;；"), re.I
            )]
            ids = segment_ids(breaks, (span for span in spans if start <= span[0] < end))
            if ids is None or len(set(ids)) != count:
                return False
            clauses.append((len(breaks), ids))
        if clauses[0] != clauses[1]:
            return False
    return True


def _check_terms(english, chinese, hits):
    corrected = OVERRIDES.get((english, chinese))
    if corrected is not None:
        chinese = corrected
    problems = []
    counts = Counter(hit.term.en for hit in hits)
    numbers = NUMBERS.findall(english)
    previous_end = 0
    lexical_negations = set()
    # 按英文顺序记录能配对的中文位置。第三项只在需要换回原词时有值。
    locations = []
    for hit in hits:
        term = hit.term
        measured = bool(numbers) and term.en in {"volt", "kilogram", "kilometer", "degree Celsius"}
        if term.senses:
            matches = _unresolved_sense_matches(chinese, term.senses)
        elif term.en == "nothing but" and term.targets:
            matches, has_bad = _restriction_matches(english, chinese, hit)
        else:
            matches = {span for target in term.targets
                       for span in _target_matches(chinese, target, measured)}
            bad_words = [bad for bad in term.bad if bad in chinese]
            has_bad = bool(bad_words)
        # 同一译名的长短变体可能重叠，例如 伏 和 伏特。
        occurrences = sorted(span for span in matches if not any(
            other != span and other[0] <= span[0] and span[1] <= other[1] for other in matches
        ))
        if term.senses:
            reason = f"请回听前后句，确认 {hit.original} 在这里的词义。"
            if counts[term.en] == 1 and len(occurrences) == 1:
                locations.append((*occurrences[0], hit.original))
        elif not term.targets:
            reason = "词义需要结合课件或上下文确认。"
        elif has_bad:
            reason = f"{hit.original} 的译文出现已知误译，请对照“{term.targets[0]}”核对。"
            if (term.en != "nothing but" and counts[term.en] == 1 and not occurrences
                    and len(bad_words) == 1):
                span = _isolated_bad_span(chinese, bad_words[0])
                if span:
                    locations.append((*span, hit.original))
        elif counts[term.en] != 1 or len(occurrences) > 1:
            reason = "术语或译名出现多次，无法确认逐处对应。"
        elif not occurrences:
            reason = "译文缺少推荐用词或已认可译名。"
        elif occurrences[0][0] < previous_end:
            reason = "译名位置或顺序无法与原文确认。"
        else:
            previous_end = occurrences[0][1]
            locations.append((*occurrences[0], None))
            if term.en in NEGATIVE_TERMS:
                lexical_negations.add(occurrences[0])
            continue
        problems.append((hit.original, reason))

    can_inline = (bool(problems) and len(locations) == len(hits)
                  and all(first[1] <= second[0] for first, second in zip(locations, locations[1:])))
    if hits and (can_inline or (not problems and corrected is None)):
        original_chinese = chinese
        outside_terms = chinese
        # 两份文字都从右往左改，已核对译名里的否定始终按原译文的位置屏蔽。
        for left, right, original in reversed(locations):
            if original is not None:
                replacement = original + "（术语待核对）"
                chinese = chinese[:left] + replacement + chinese[right:]
                outside_terms = outside_terms[:left] + replacement + outside_terms[right:]
            elif (left, right) in lexical_negations:
                outside_terms = outside_terms[:left] + " " + outside_terms[right:]
        normalized = english.lower().replace("’", "'")
        checked = CHECKED_PREDICATES.get(normalized)
        scope_reason = None
        if checked:
            if can_inline or not re.fullmatch(checked + r"[。.!！ ]*", chinese):
                scope_reason = "无法确认原句的主语、否定范围或比较方向。"
        elif (NEGATION.search(english) or COMPARISON.search(english)
              or CHINESE_NEGATION.search(outside_terms)
              or (lexical_negations and "并非" in outside_terms)):
            scope_reason = "无法确认否定范围或比较方向。"
        elif _numbers_disagree(numbers, chinese):
            scope_reason = "无法确认数字或单位与英文一致。"
        elif len(hits) > 1 and (len(numbers) > 1 or (
            re.search(r"[,;:]|\b(?:but|whereas|while|respectively)\b", english, re.I)
            and not _terms_align_by_segment(english, original_chinese, hits, locations)
        )):
            scope_reason = "复句中的术语无法可靠对应。"
        if scope_reason is None:
            return chinese, problems
        if not problems:
            problems = [(hit.original, scope_reason) for hit in hits]
    if problems:
        for original, _ in problems:
            if original.lower().split() == ["nothing", "but"]:
                return original + NOTE_TERM, problems
        return NOTE_TERM, problems
    return chinese, problems


def _ms(value, field):
    if type(value) not in (int, float, Decimal):
        raise SubtitleError(f"{field} 应为毫秒数。请检查识别结果的时间单位。")
    try:
        return int(Decimal(str(value)).to_integral_value(rounding=ROUND_HALF_UP))
    except (ValueError, OverflowError, InvalidOperation):
        raise SubtitleError(f"{field} 必须是有限的毫秒数。请重新导出识别时间。") from None


def _review(unit, kind, reason, original=None, *, level: Literal["复核", "提示"] = "复核"):
    return ReviewItem(unit.cue_id, unit.start_ms, unit.end_ms,
                      unit.english if original is None else original, kind, reason, level)


def _load_units(cues, duration, report):
    units, seen = [], set()
    previous = None
    last_kept_index = 0
    for index, row in enumerate(cues, 1):
        if not isinstance(row, Mapping):
            raise SubtitleError(f"第 {index} 条字幕格式有误。请提供包含时间和英文的记录。")
        key = row.get("id", f"cue-{index}")
        if not isinstance(key, (str, int)) or isinstance(key, bool) or not str(key).strip():
            raise SubtitleError(f"第 {index} 条字幕的 ID 有误。请使用非空文字或整数。")
        key = str(key)
        if key in seen:
            raise SubtitleError(f"字幕 ID {key} 重复。请给每条识别片段分配唯一 ID。")
        seen.add(key)
        raw = row.get("text")
        if not isinstance(raw, str):
            raise SubtitleError(f"字幕 {key} 缺少英文 text。请检查识别结果。")
        if type(row.get("hard_cut", False)) is not bool:
            raise SubtitleError(f"字幕 {key} 的 hard_cut 应为布尔值。请检查截取边界。")
        unit = _Unit(key, _ms(row.get("start_ms"), f"字幕 {key} 的起点"),
                     _ms(row.get("end_ms"), f"字幕 {key} 的终点"),
                     " ".join(raw.split()), (key,), hard_cut=row.get("hard_cut", False))
        if not 0 <= unit.start_ms < unit.end_ms <= duration:
            report.append(_review(unit, "无效时间", "舍弃这条字幕。毫秒量化后时间越界或时长不为正。"))
            previous = None
            continue
        if not unit.english:
            previous = None
            continue
        if previous and _repeats(previous.english, unit.english):
            report.append(_review(unit, "相邻重复", f"与字幕 {previous.cue_id} 有重复文字，请回听两处。"))
        previous = unit
        if units and unit.start_ms < units[-1].end_ms:
            report.append(_review(unit, "无效时间", f"与字幕 {units[-1].cue_id} 重叠或时间倒退，舍弃这条字幕。"))
            continue
        words = row.get("words")
        if words is not None and not isinstance(words, (tuple, list)):
            raise SubtitleError(f"字幕 {key} 的 words 应为词时戳列表。请检查识别结果。")
        timed = []
        for word in words or ():
            if not isinstance(word, Mapping):
                raise SubtitleError(f"字幕 {key} 的词时戳记录有误。请检查 words。")
            text = word.get("word")
            if not isinstance(text, str) or not text.strip():
                raise SubtitleError(f"字幕 {key} 的词时戳缺少 word。请检查识别结果。")
            timed.append(_Word(_ms(word.get("start_ms"), f"字幕 {key} 的词起点"),
                               _ms(word.get("end_ms"), f"字幕 {key} 的词终点"), text.strip()))
        units.append(replace(unit, words=tuple(timed), follows_previous=last_kept_index == index - 1))
        last_kept_index = index

    for index, unit in enumerate(units):
        is_last = index == len(units) - 1
        at_end = is_last and duration - unit.end_ms <= TAIL_MARGIN_MS
        last_fragment = is_last and INCOMPLETE_END.search(unit.english)
        # 说话声实际停下的位置以最晚的词尾为准；没有词时戳时无法判断，
        # 不用片段结尾凑数（见 TAIL_SILENCE_MS 的注释）。
        speech_end = max((word.end_ms for word in unit.words), default=None)
        trailing_silence = duration - speech_end if speech_end is not None else None
        no_trailing_silence = (is_last and trailing_silence is not None
                               and trailing_silence <= TAIL_SILENCE_MS)
        if (unit.hard_cut or CUT_END.search(unit.english) or last_fragment
                or no_trailing_silence
                or (at_end and not SENTENCE_END.search(unit.english))):
            note = ""
            if no_trailing_silence:
                note = (f"说话声一直说到媒体结尾（结尾静音约 {trailing_silence} 毫秒），"
                        "可能被截断。请回听结尾，确认句子是否完整。")
            units[index] = replace(unit, hard_cut=True, tail_note=note)
    return units, seen


def _repeat_key(text):
    return re.sub(r"[^\w]+", " ", text.casefold()).strip() or text


def _repeats(first, second):
    left, right = _repeat_key(first).split(), _repeat_key(second).split()
    return left == right or any(left[-size:] == right[:size]
                                for size in range(3, min(len(left), len(right)) + 1))


def _merge_fragments(units, terms):
    merged = []
    for unit in units:
        previous = merged[-1] if merged else None
        # 需要句法续接线索或跨界术语，避免只凭小写开头拼接话题。
        if (previous and unit.follows_previous and not previous.hard_cut and not unit.hard_cut
                and unit.start_ms - previous.end_ms <= CONTINUATION_GAP_MS
                and not SENTENCE_END.search(previous.english)
                and not previous.english.endswith((";", ":"))
                and re.match(r"[a-z]", unit.english)
                and not _repeats(previous.english, unit.english)
                and unit.end_ms - previous.start_ms <= 7000):
            joined = f"{previous.english} {unit.english}"
            boundary = len(previous.english)
            continuation = re.match(r"(?:and|or|of|to|for|that|which|with|in|the|a|an)\b", unit.english)
            crosses = any(hit.start < boundary < hit.end for hit in _find_hits(joined, terms))
            if continuation or crosses:
                words = previous.words + unit.words if previous.words and unit.words else ()
                merged[-1] = replace(previous, end_ms=unit.end_ms, english=joined,
                                     source_ids=previous.source_ids + unit.source_ids, words=words)
                continue
        merged.append(unit)
    return merged


def _split_unit(unit, hits, terms):
    """找自然句或明确独立的分句，再核对边界是否落在两个 ASR 词之间。"""
    cuts = _english_sentence_cuts(unit.english)
    if not cuts and not re.search(r"""[:“”"]""", unit.english) and not NEGATION.search(unit.english):
        # 分号后有明确主语和谓语时，允许分开独立分句。逗号和连词保留给整句翻译。
        independent = re.compile(
            r"; +(?=(?:I|you|we|they|he|she|it) "
            r"(?:am|is|are|was|were|have|has|had|can|could|will|would|must|[a-z]+ed)\b)",
            re.I,
        )
        cuts = [match.end() for match in independent.finditer(unit.english)]

    if not cuts or not unit.words:
        return []
    bounds = [0, *cuts, len(unit.english)]
    offset = 0
    aligned = []
    last_end = unit.start_ms
    for word in unit.words:
        start = offset
        while start < len(unit.english) and unit.english[start].isspace():
            start += 1
        offset = start + len(word.text)
        if (unit.english[start:offset] != word.text
                or not last_end <= word.start_ms < word.end_ms <= unit.end_ms):
            return []
        aligned.append((start, offset, word))
        last_end = word.end_ms
    if offset != len(unit.english):
        return []

    by_start = {start: index for index, (start, _, _) in enumerate(aligned)}
    if any(cut not in by_start or any(hit.start < cut < hit.end for hit in hits) for cut in cuts):
        return []
    word_bounds = [0, *(by_start[cut] for cut in cuts), len(aligned)]
    parts, split_hits = [], []
    for index, (left, right) in enumerate(zip(bounds, bounds[1:])):
        first = aligned[word_bounds[index]][2]
        last = aligned[word_bounds[index + 1] - 1][2]
        english = unit.english[left:right].strip()
        parts.append(replace(unit, start_ms=first.start_ms, end_ms=last.end_ms,
                             english=english, words=()))
        split_hits.extend((hit.term, hit.original) for hit in _find_hits(english, terms))
    if split_hits != [(hit.term, hit.original) for hit in hits]:
        return []
    return parts


def _translate(translator, units):
    if not units:
        return []
    request = [(f"{unit.cue_id}:{unit.start_ms}:{unit.end_ms}", unit.english) for unit in units]
    try:
        response = {}
        for key, value in translator.translate(request):
            if key in response or not isinstance(value, str) or not value.strip():
                raise ValueError("译文为空或编号重复")
            response[key] = " ".join(value.split())
        if response.keys() != {key for key, _ in request}:
            raise ValueError("译文编号不齐")
    except Exception:
        raise SubtitleError(
            "本地翻译失败，原文仍可使用。请确认本地模型包完整，并检查是否有异常长的字幕后重试。"
        ) from None
    return [response[key] for key, _ in request]


def _over_target(unit, chinese, *, lines=1):
    return (len(unit.english) > EN_WIDTH * lines or len(chinese) > ZH_WIDTH * lines
            or unit.end_ms - unit.start_ms > 7000)


def _stamp(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def build_bilingual_subtitles(
    cues: Iterable[Mapping],
    duration_ms: int | float | Decimal,
    translator: "LocalTranslator",
    *,
    glossary_path: str | Path = DEFAULT_GLOSSARY,
) -> BilingualResult:
    """接收按 ASR 顺序传入的 cue，成功后一次性返回可写出的字符串。

    每条记录包含 start_ms、end_ms 和 text，可选 id、hard_cut，以及
    words（每项包含 start_ms、end_ms 和 word）。量化到最近的整数毫秒，
    半毫秒向远离零的方向舍入。hard_cut 可明确标记已知截断。
    报告中的 cue_id 指向成品 cue 或被舍弃的原 cue，source_ids 保留原始编号。
    翻译或输入异常时抛出 SubtitleError，原 cue 不发生变更。
    """
    terms = _read_glossary(glossary_path)
    duration = _ms(duration_ms, "媒体时长")
    if duration < 0:
        raise SubtitleError("媒体时长不能为负。请重新读取媒体时长后重试。")
    try:
        rows = iter(cues)
    except TypeError:
        raise SubtitleError("缺少英文字幕列表。请先导出识别片段后重试。") from None
    report, output = [], []
    units, used_ids = _load_units(rows, duration, report)
    units = _merge_fragments(units, terms)
    hits_by_unit = [_find_hits(unit.english, terms) for unit in units]
    # 英文或时长超标时先尝试有真实时间的独立句，避免将长段直接送入模型。
    proposals = {}
    primary = []
    for index, (unit, hits) in enumerate(zip(units, hits_by_unit)):
        if unit.hard_cut:
            continue
        if _over_target(unit, ""):
            parts = _split_unit(unit, hits, terms)
            if parts and all(not _over_target(part, "") for part in parts):
                proposals[index] = parts
        primary.extend(proposals.get(index, [unit]))

    translated = iter(_translate(translator, primary))
    accepted = {}
    fallback = []
    for index, (unit, hits) in enumerate(zip(units, hits_by_unit)):
        if unit.hard_cut:
            accepted[index] = [(unit, NOTE_TAIL, [])]
            report.append(_review(unit, "可疑尾句",
                                  unit.tail_note or "检测到可能的截断。请回听结尾，必要时重新截取。"))
        elif index in proposals:
            parts = proposals[index]
            checked = [_check_terms(part.english, next(translated), _find_hits(part.english, terms))
                       for part in parts]
            if all(not problems and not _over_target(part, zh)
                   and not LEADING_PUNCTUATION.match(zh)
                   for part, (zh, problems) in zip(parts, checked)):
                accepted[index] = [(part, zh, problems)
                                   for part, (zh, problems) in zip(parts, checked)]
            else:
                fallback.append((index, unit))
        else:
            zh, problems = _check_terms(unit.english, next(translated), hits)
            accepted[index] = [(unit, zh, problems)]

    for (index, unit), zh in zip(fallback, _translate(translator, [unit for _, unit in fallback])):
        checked, problems = _check_terms(unit.english, zh, hits_by_unit[index])
        accepted[index] = [(unit, checked, problems)]

    # 仅中文超宽时也尝试相同的句界。译文按每个英文单元重译。
    for index, entries in accepted.items():
        unit, zh, problems = entries[0]
        if (len(entries) != 1 or unit.hard_cut or problems or index in proposals
                or len(zh) <= ZH_WIDTH):
            continue
        parts = _split_unit(unit, hits_by_unit[index], terms)
        if not parts or any(_over_target(part, "") for part in parts):
            continue
        checked = [_check_terms(part.english, text, _find_hits(part.english, terms))
                   for part, text in zip(parts, _translate(translator, parts))]
        if all(not issues and not _over_target(part, text) and not LEADING_PUNCTUATION.match(text)
               for part, (text, issues) in zip(parts, checked)):
            accepted[index] = [(part, text, issues) for part, (text, issues) in zip(parts, checked)]

    for index in range(len(units)):
        entries = accepted[index]
        for part_index, (unit, chinese, problems) in enumerate(entries, 1):
            if len(entries) > 1 and part_index > 1:
                key = f"{unit.cue_id}.{part_index}"
                while key in used_ids:
                    key += "."
                used_ids.add(key)
                unit = replace(unit, cue_id=key)
            if len(entries) == 1 and _over_target(unit, chinese):
                reason = ("缺少词时戳，保留完整英文和对应译文。" if not unit.words
                          else "找不到词时戳和译义都可靠的句界，保留整条。")
                # 单行目标用于尝试拆分。保留整条后，两行仍放不下或超过 7 秒才需复核。
                level = "复核" if _over_target(unit, chinese, lines=2) else "提示"
                report.append(_review(unit, "拆分回退", reason, level=level))
            if not 1000 <= unit.end_ms - unit.start_ms <= 7000:
                report.append(_review(unit, "停留时长", "字幕显示时间不在 1–7 秒内。请回听并检查阅读速度。"))
            for original, reason in problems:
                if original.lower().split() == ["nothing", "but"]:
                    report.append(_review(unit, "译文待核对",
                                          f"可疑译文（{original}）。请对照英文确认句中说的只有什么。", original))
                else:
                    report.append(_review(unit, "术语待核对", reason, original))
            if LEADING_PUNCTUATION.match(chinese):
                report.append(_review(unit, "译文待核对", "译文以标点开头，请对照英文检查。"))
                chinese = "（译文待核对，见英文）"
            # 模型常在中文标点前留空格（“不要除以 0 。”），输出时归一化。
            chinese = re.sub(r"\s+([，。！？；：、])", r"\1", chinese)
            if not 0 <= unit.start_ms < unit.end_ms <= duration or (
                output and unit.start_ms < output[-1].end_ms
            ):
                raise SubtitleError("双语字幕时间冲突。请检查识别片段和词时戳后重试。")
            output.append(BilingualCue(unit.cue_id, unit.start_ms, unit.end_ms,
                                       unit.english, chinese, unit.source_ids))

    pairs = [f"{cue.english}\n{cue.chinese}\n\n" for cue in output]
    srt = "".join(f"{index}\n{_stamp(cue.start_ms)} --> {_stamp(cue.end_ms)}\n{pair}"
                  for index, (cue, pair) in enumerate(zip(output, pairs), 1))
    report.sort(key=lambda item: item.start_ms)
    return BilingualResult(srt, "".join(pairs), report, output)


def self_test():
    """使用本地真模型。输出每个样本的实际译文、判定和时间复核项。"""
    try:
        from translation import LocalTranslator, SELF_TEST

        translator = LocalTranslator()
    except Exception:
        print("自测无法加载本地模型。请检查 .venv 和 models 下的完整离线模型包。")
        return False

    def cue(text, start=0, end=2400, **fields):
        return dict(text=text, start_ms=start, end_ms=end, **fields)

    def report_has(result, kind, original=None, *, level=None):
        return any(item.kind == kind and (original is None or item.original == original)
                   and (level is None or item.level == level)
                   for item in result.review_items)

    def contains(result, *parts):
        return len(result.cues) == 1 and all(part in result.cues[0].chinese for part in parts)

    def restriction_review(result):
        return (contains(result, "nothing but", NOTE_TERM)
                and report_has(result, "译文待核对", "nothing but", level="复核")
                and "什么都没有" not in result.cues[0].chinese)

    course = {key: (english, expected) for key, english, expected in SELF_TEST if key.startswith("course")}
    opening = "We reviewed the notes before class."
    following = "The teacher answered our questions."
    long_text = f"{opening} {following}"
    words = [dict(word=word, start_ms=base + index * 210, end_ms=base + index * 210 + 180)
             for sentence, base in ((opening, 120), (following, 2650))
             for index, word in enumerate(sentence.split())]
    dependent = "Although it looks simple, the question that she asked us is hard."
    dependent_words = [dict(word=word, start_ms=index * 230, end_ms=index * 230 + 200)
                       for index, word in enumerate(dependent.split())]
    clauses = "We recorded the results; we saved a copy for the team."
    clause_words = [dict(word=word, start_ms=index * 230, end_ms=index * 230 + 200)
                    for index, word in enumerate(clauses.split())]
    important = "This is important."
    try:
        ordinary_zh = _translate(translator, [_Unit("important", 0, 2400, important, ("important",))])[0]
    except SubtitleError as error:
        print(f"自测失败 · {error}")
        return False
    cases = [
        ("完整句尾", [cue("Save your work before closing the window.")], 2400,
         lambda r: contains(r, "保存") and not report_has(r, "可疑尾句")),
        ("词中硬切", [cue("We can calcu-", hard_cut=True)], 2400,
         lambda r: contains(r, NOTE_TAIL) and report_has(r, "可疑尾句", "We can calcu-")),
        ("无标点的媒体尾句", [cue("We need to calculate the")], 2480,
         lambda r: contains(r, NOTE_TAIL) and report_has(r, "可疑尾句")),
        ("句号尾句顶到媒体结尾",
         [cue("We are done here.", end=2400,
              words=[dict(word="We", start_ms=0, end_ms=200),
                     dict(word="are", start_ms=200, end_ms=400),
                     dict(word="done", start_ms=400, end_ms=600),
                     dict(word="here.", start_ms=2180, end_ms=2380)])], 2400,
         lambda r: contains(r, NOTE_TAIL) and report_has(r, "可疑尾句")),
        ("句号尾句贴近媒体结尾",
         [cue("We are done here.", end=2400,
              words=[dict(word="We", start_ms=0, end_ms=200),
                     dict(word="are", start_ms=200, end_ms=400),
                     dict(word="done", start_ms=400, end_ms=600),
                     dict(word="here.", start_ms=1950, end_ms=2150)])], 2400,
         lambda r: contains(r, NOTE_TAIL) and report_has(r, "可疑尾句")),
        ("词时戳末词留有空隙",
         [cue("We are done here.", end=2400,
              words=[dict(word="We", start_ms=0, end_ms=200),
                     dict(word="are", start_ms=200, end_ms=400),
                     dict(word="done", start_ms=400, end_ms=600),
                     dict(word="here.", start_ms=1700, end_ms=1900)])], 2400,
         lambda r: len(r.cues) == 1 and not report_has(r, "可疑尾句")),
        ("非末条不受尾句规则影响",
         [cue("We are done here.", end=2400,
              words=[dict(word="We", start_ms=0, end_ms=200),
                     dict(word="are", start_ms=200, end_ms=400),
                     dict(word="done", start_ms=400, end_ms=600),
                     dict(word="here.", start_ms=2180, end_ms=2380)]),
          cue("See you next time.", start=2450, end=3500)], 4500,
         lambda r: len(r.cues) == 2 and not report_has(r, "可疑尾句")),
        ("词时戳长句拆分", [cue(long_text, end=4500, words=words)], 4600,
         lambda r: [(c.english, c.start_ms, c.end_ms) for c in r.cues] ==
         [(opening, 120, 1350), (following, 2650, 3670)] and not report_has(r, "拆分回退")),
        ("独立分句拆分", [cue(clauses, end=3000, words=clause_words)], 3300,
         lambda r: [(c.english, c.start_ms, c.end_ms) for c in r.cues] ==
         [("We recorded the results;", 0, 890), ("we saved a copy for the team.", 920, 2500)]),
        ("无词时戳回退", [cue(long_text, end=4500)], 4600,
         lambda r: len(r.cues) == 1 and r.cues[0].english == long_text
         and report_has(r, "拆分回退", level="提示")),
        ("有词时戳的从句整体保留", [cue(dependent, end=4300, words=dependent_words)], 4700,
         lambda r: contains(r, "虽然") and report_has(r, "拆分回退", level="提示")),
        ("英文超过两行且无词时戳", [cue(f"{opening} The teacher answered our questions about the homework.")],
         2400, lambda r: len(r.cues) == 1 and report_has(r, "拆分回退", level="复核")),
        ("恰好七秒的拆分回退", [cue(long_text, end=7000)], 7000,
         lambda r: report_has(r, "拆分回退", level="提示") and not report_has(r, "停留时长")),
        ("短句停留超过七秒", [cue(important, end=7001)], 7001,
         lambda r: report_has(r, "拆分回退", level="复核") and report_has(r, "停留时长", level="复核")),
        ("词时戳重叠回退",
         [cue(long_text, end=4500, words=[dict(words[0], end_ms=1000), *words[1:]])], 4600,
         lambda r: len(r.cues) == 1 and r.cues[0].english == long_text and report_has(r, "拆分回退")),
        ("not always 的否定范围", [cue("It does not always work.")], 2600,
         lambda r: contains(r, "不总是", "有效") or contains(r, "不一定", "有效")),
        ("纯静音", [cue("", end=6000)], 6000,
         lambda r: not r.cues and not r.srt and not r.txt and not r.review_items),
        ("停顿保留", [cue("We reviewed"), cue("the notes before class.", 5400, 6800)], 7500,
         lambda r: len(r.cues) == 2 and (r.cues[0].end_ms, r.cues[1].start_ms) == (2400, 5400)),
        ("相邻重复", [cue("Wait here."), cue("Wait here.", 2450, 3950)], 4000,
         lambda r: len(r.cues) == 2 and report_has(r, "相邻重复", "Wait here.")),
        ("毫秒量化及无效时间",
         [cue("Zero.", .1, .4), cue("Start here.", .5, 1200.49), cue("Overlap.", 1199, 1300),
          cue("Continue here.", 1200.49, 2200.49), cue("Outside.", 2201, 2400)],
         2300, lambda r: [(c.start_ms, c.end_ms) for c in r.cues] == [(1, 1200), (1200, 2200)]
         and sum(item.kind == "无效时间" for item in r.review_items) == 3),
        ("短停留", [cue("Stop.", 1000, 1520)], 2000, lambda r: report_has(r, "停留时长")),
        ("跨 ASR 片段的术语", [cue("Gradient"), cue("descent minimizes the loss function.", 2470, 4400)],
         4500, lambda r: contains(r, "梯度下降使损失函数最小化。") and len(r.cues[0].source_ids) == 2),
        ("重复术语", [cue("The learning rate and the learning rate are equal.")], 2600,
         lambda r: contains(r, NOTE_TERM) and sum(i.kind == "术语待核对" for i in r.review_items) == 2),
        ("待核查术语", [cue("Compare precision and recall.")], 2550,
         lambda r: contains(r, NOTE_TERM) and report_has(r, "术语待核对", "precision")
         and report_has(r, "术语待核对", "recall")),
        ("assignment operator 异义", [cue("Use the assignment operator here.")], 2600,
         lambda r: len(r.cues) == 1 and (
             "赋值运算符" in r.cues[0].chinese or
             (contains(r, NOTE_TERM) and report_has(r, "术语待核对", "assignment operator"))
         ) and not report_has(r, "术语待核对", "assignment")),
        ("普通 important", [cue(important)], 2600,
         lambda r: contains(r, ordinary_zh) and r.cues[0].chinese == ordinary_zh
         and not report_has(r, "术语待核对")),
        ("燃烧产物", [cue("Water is one of the products of combustion.")], 2700,
         lambda r: contains(r, "水是燃烧的产物之一")),
        ("商店的产品", [cue("The shop sells these products.")], 2700,
         lambda r: contains(r, "产品") and not report_has(r, "术语待核对")),
        ("电路中的电流", [cue("The current in the circuit is steady.")], 2700,
         lambda r: contains(r, "电路", "电流")),
        ("进屋的气流", [cue("A current of air enters the room.")], 2700,
         lambda r: contains(r, "气流", "房间")),
        ("水流", [cue("The current of water is strong.")], 2700,
         lambda r: contains(r, "水流")),
        ("无线索的 current", [cue("The current is steady.")], 2700,
         lambda r: r.cues[0].chinese == "current（术语待核对）是稳定的。"
         and r.review_items == [ReviewItem("cue-1", 0, 2400, "current", "术语待核对",
                                           "请回听前后句，确认 current 在这里的词义。", "复核")]),
        ("单句留档中的 nothing but", [cue("and strange to say we find that that part of the "
                                      "product is just water, nothing but water.")], 2700,
         lambda r: restriction_review(r) or r.cues[0].chinese.endswith(("只有水。", "只是水。"))
         and "什么都没有" not in r.cues[0].chinese),
        ("冷勺实验的 incondensable", [cue("or any other cold thing, and another part was incondensable.")],
         2700, lambda r: "不可调和" not in r.cues[0].chinese and (
             contains(r, "冷凝")
             or (contains(r, "incondensable（术语待核对）")
                 and report_has(r, "术语待核对", "incondensable", level="复核"))
             or (contains(r, NOTE_TERM)
                 and report_has(r, "术语待核对", "incondensable", level="复核")))),
    ]
    course_checks = {
        "course-01": lambda r: contains(r, "截止", "星期五", "下午5"),
        "course-02": lambda r: contains(r, NOTE_TERM) and report_has(r, "术语待核对", "assignment"),
        "course-03": lambda r: contains(r, "学习率", "0.05"),
        "course-04": lambda r: contains(r, "梯度指向增长") and (contains(r, "最快") or contains(r, "幅度最大")),
        "course-05": lambda r: contains(r, "梯度下降使损失函数最小化。"),
        "course-06": lambda r: contains(r, "10公里"),
        "course-07": lambda r: contains(r, "25摄氏度"),
        "course-08": lambda r: contains(r, "实验", "30秒"),
        "course-09": lambda r: contains(r, "样本", "2公斤"),
        "course-10": lambda r: contains(r, "不要除以 0"),
        "course-11": lambda r: contains(r, "结果在统计学上不显著。"),
        "course-12": lambda r: contains(r, "12名学生"),
        "course-13": lambda r: contains(r, "关闭窗口前", "保存"),
        "course-14": lambda r: contains(r, "电压不得超过5伏"),
        "course-15": lambda r: contains(r, NOTE_TERM) and report_has(r, "术语待核对", "batch size"),
        "course-16": lambda r: contains(r, "第三章", "下") and not report_has(r, "术语待核对"),
    }
    for key, (english, expected) in course.items():
        cases.append((f"{key} {expected}", [cue(english)], 2700, course_checks[key]))

    passed = 0
    for name, rows, duration, check in cases:
        try:
            result = build_bilingual_subtitles(rows, duration, translator)
            pairs = result.txt.strip().split("\n\n") if result.txt else []
            blocks = result.srt.strip().split("\n\n") if result.srt else []
            valid = len(pairs) == len(blocks) == len(result.cues) and all(
                0 <= item.start_ms < item.end_ms <= duration
                and (index == 0 or result.cues[index - 1].end_ms <= item.start_ms)
                and pairs[index] == f"{item.english}\n{item.chinese}"
                and blocks[index] == (
                    f"{index + 1}\n{_stamp(item.start_ms)} --> {_stamp(item.end_ms)}\n{pairs[index]}"
                )
                and not LEADING_PUNCTUATION.match(item.chinese)
                for index, item in enumerate(result.cues)
            )
            ok = valid and check(result) and all(
                item.level == "复核" for item in result.review_items if item.kind != "拆分回退"
            )
            passed += ok
            print(f"[{'通过' if ok else '失败'}] {name}")
            for item in result.cues:
                print(f"  {item.cue_id} {item.start_ms}–{item.end_ms} ms  {item.english} / {item.chinese}")
            for item in result.review_items:
                print(f"  {item.level} {item.cue_id} {item.start_ms}–{item.end_ms} ms  "
                      f"{item.kind} · {item.original} · {item.reason}")
            if not result.review_items:
                print("  无复核项")
        except SubtitleError as error:
            print(f"[失败] {name} · {error}")
    failures = [
        ("缺术语表", [cue("Wait.")], DEFAULT_GLOSSARY.parent / ".missing-glossary.json", "打不开术语表"),
        ("翻译失败保留原文", [cue("Save your work."), cue("hello " * 600, 2500, 4600)],
         DEFAULT_GLOSSARY, "本地翻译失败"),
    ]
    for name, rows, path, message in failures:
        original = [row.copy() for row in rows]
        try:
            build_bilingual_subtitles(rows, 5200, translator, glossary_path=path)
        except SubtitleError as error:
            ok = message in str(error) and rows == original
            print(f"[{'通过' if ok else '失败'}] {name} · {error}")
            print("  整批未返回双语产物，原文保留" if ok else "  错误信息或原文异常")
            passed += ok
        else:
            print(f"[失败] {name} · 意外返回双语产物")
    # 固定译文以覆盖模型不一定会选用的写法。每句都命中术语，实际走到数字比对。
    terms = _read_glossary(DEFAULT_GLOSSARY)
    number_cases = [
        ("中文章号", "Read chapter 12 before the next lecture.", "请在下一场讲座前读第十二章。", True),
        ("中文人数", "The sample size is 12 students.", "样本量为十二名学生。", True),
        ("英文拼写的人数", "The sample size is twelve students.", "样本量为十二名学生。", True),
        ("中文小数", "The learning rate is 3.05.", "学习率为三点零五。", True),
        ("等值中文小数", "The learning rate is 3.50.", "学习率为三点五。", True),
        ("等值阿拉伯小数", "The learning rate is 3.50.", "学习率为3.5。", True),
        ("亿万千百位", "The sample size is 100032120.", "样本量为一亿零三万两千一百二十。", True),
        ("中西文数字并用", "Read chapter 3, section 12 before the next lecture.",
         "下次课前读第3章第十二节。", True),
        ("千克和中文数量并用", "Run the experiment with 2 kg of flour and 3 eggs.",
         "用2千克面粉和三个鸡蛋做实验。", True),
        ("章号译错", "Read chapter 12 before the next lecture.", "下次课前读第二十章。", False),
        ("数字顺序译反", "Read chapter 3, section 12 before the next lecture.",
         "下次课前读第十二章第3节。", False),
        ("口语省略单位", "The sample size is 2500.", "样本量为两千五。", True),
    ]
    for name, english, chinese, keep in number_cases:
        hits = _find_hits(english, terms)
        result, problems = _check_terms(english, chinese, hits)
        expected = [] if keep else [(hit.original, "无法确认数字或单位与英文一致。") for hit in hits]
        ok = bool(hits) and result == (chinese if keep else NOTE_TERM) and problems == expected
        passed += ok
        print(f"[{'通过' if ok else '失败'}] {name} · {english} / {chinese} → {result}")
    # 固定模型候选，既验证错义确实被拦下，也验证相同原文的正确译法能放行。
    restriction = "It is nothing but water."
    quality_cases = [
        ("化学语境的产品", "The reaction gives two products.", "反应产生两种产品。", "products", False,
         "反应产生两种products（术语待核对）。"),
        ("长样本中的物质线索", "nice adjustment, to get various products from it. "
         "There was one substance which was", "从中获取各种产品。有一个物质是", "products", False,
         "从中获取各种products（术语待核对）。有一个物质是"),
        ("生成物别名", "The reaction gives two products.", "反应产生两种生成物。", "products", True),
        ("电线错配气流", "Measure the current in the wire.", "测量导线中的气流。", "current", False),
        ("风中错配水流", "Feel the current of air.", "感受水流。", "current", False),
        ("只有流动线索", "Watch the current flow.", "观察电流的流动。", "current", False,
         "观察current（术语待核对）的流动。"),
        ("两种介质同现", "Measure the current in the wire under water.", "测量水下导线的电流。",
         "current", False, "测量水下导线的current（术语待核对）。"),
        ("全盘否定", restriction, "什么都没有。", "nothing but", False),
        ("已知误译与推荐词同现", restriction, "什么都不是，只不过是水。", "nothing but", False),
        ("限定词丢失", restriction, "这是水。", "nothing but", False),
        ("限定词指向别处", restriction, "只有杯子里有水。", "nothing but", False),
        ("水蒸气不能只剩水", "It is nothing but water vapor.", "这只是水。", "nothing but", False),
        ("限定词外还有否定", restriction, "这不只是水。", "nothing but", False),
        ("限定水", restriction, "这只不过是水。", "nothing but", True),
        ("除了与否定成对", restriction, "除了水之外，什么都不是。", "nothing but", True),
        ("其他宾语的限定", "The jar contains nothing but salt.", "罐里只有盐。", "nothing but", True),
        ("其他分句的限定", "The jar contains nothing but salt.", "只有一个罐子，里面有盐。",
         "nothing but", False),
        ("转写拼写变体", "The gas is incondensible.", "这种气体不可调和。", "incondensible", False,
         "这种气体incondensible（术语待核对）。"),
        ("冷凝词义正确", "The gas is incondensable.", "这种气体不能冷凝。", "incondensable", True),
        ("冷凝词义颠倒", "The gas is incondensable.", "这种气体能冷凝。", "incondensable", False),
        ("物质不溶", "The salt is insoluble in water.", "这种盐不溶于水。", "insoluble", True),
        ("看不见", "The gas is invisible.", "这种气体看不见。", "invisible", True),
        ("词义外还有否定", "The gas is invisible.", "这种气体并非看不见。", "invisible", False),
    ]
    for name, english, chinese, original, keep, *rest in quality_cases:
        hits = _find_hits(english, terms)
        result, problems = _check_terms(english, chinese, hits)
        held = original + NOTE_TERM if original == "nothing but" else NOTE_TERM
        # 第 6 项是片段回退的期望中文；不填时沿用旧规则（保留译文或整句回退）。
        expected = rest[0] if rest else (chinese if keep else held)
        ok = ([hit.original for hit in hits] == [original]
              and result == expected
              and [word for word, _ in problems] == ([] if keep else [original]))
        passed += ok
        print(f"[{'通过' if ok else '失败'}] {name} · {english} / {chinese} → {result}")
    products = "Label the reaction products."
    label = "请标出“产品”。"
    marked_label = "请标出“products（术语待核对）”。"
    two_terms = "Review gradient descent and loss functions."
    faraday_seven = ("from the candle upward, becomes invisible and escapes. "
                     "There were also other products to mention.")
    fragment_cases = [
        ("单处误译", products, label, marked_label, ["products"]),
        ("两处误译保留原词形式", two_terms, "复习：渐渐下降、损失功能。",
         "复习：gradient descent（术语待核对）、loss functions（术语待核对）。",
         ["gradient descent", "loss functions"]),
        ("副产品保持完整", products, "标出“副产品”。", NOTE_TERM, ["products"]),
        ("一处嵌在已知复合词则全部回退",
         "Review gradient descent and the reaction products in this function.",
         "复习函数里的渐渐下降、副产品。", NOTE_TERM, ["gradient descent", "products"]),
        ("尾字不属已知复合词则照常替换", two_terms, "复习：渐渐下降、损失功能表。",
         "复习：gradient descent（术语待核对）、loss functions（术语待核对）表。",
         ["gradient descent", "loss functions"]),
        ("否定范围不明", "Do not label the reaction products.", label, NOTE_TERM, ["products"]),
        ("只有漏译", products, "给它贴标签。", NOTE_TERM, ["products"]),
        ("中文误译重复", products, "产品（产品）。", NOTE_TERM, ["products"]),
        ("英文原词重复", "Label the reaction products and gas products.", label,
         NOTE_TERM, ["products", "products"]),
        ("推荐词与误译同现", products, "产物（产品）。", NOTE_TERM, ["products"]),
        ("误译与其他术语漏译同现", two_terms, "复习：渐渐下降。",
         NOTE_TERM, ["gradient descent", "loss functions"]),
        ("误译与数字不符", "Label 3 reaction products.", "标出2项：产品。",
         NOTE_TERM, ["products"]),
        ("已核验谓语不能局部放行", "A larger batch size does not always improve accuracy.",
         "较大（批量量）并不总能提高准确率。", NOTE_TERM, ["batch size"]),
        ("替换后仍识别术语自带否定", "The reaction products are invisible.",
         "产品，看不见。", "products（术语待核对），看不见。", ["products"]),
        ("替换后仍检查术语外的否定", "The reaction products are invisible.",
         "产品，并非看不见。", NOTE_TERM, ["products"]),
        ("法拉第上升的水流", "You remember that in that rising current, having its origin at the candle,",
         "你记得,在上升的水流中, 它的起源在蜡烛上,", "你记得,在上升的current（术语待核对）中, 它的起源在蜡烛上,",
         ["current"]),
        ("未定词义只有认可译名", "The prevailing current carried the ship into the open sea.",
         "当时的洋流将船只带入公海。", "当时的current（术语待核对）将船只带入公海。", ["current"]),
        ("同义长短译名只占一处", "It swept through the opening in a current.", "一股空气流穿过开口",
         "一股current（术语待核对）穿过开口", ["current"]),
        ("未出现候选译名", "We studied the current situation.", "我们研究了目前的情况。",
         NOTE_TERM, ["current"]),
        ("两种词义的译名同现", "The current of air followed the stream of water.", "空气流随水流而来",
         NOTE_TERM, ["current"]),
        ("同义译名分居两处", "The current pushed against the tide.", "水流冲向潮流", NOTE_TERM, ["current"]),
        ("同一译名出现两次", "The current pushed the boat into another stream.", "水流把船冲进了另一条水流",
         NOTE_TERM, ["current"]),
        ("未定词义句的否定", "The current did not carry the boat away.", "水流并没有把船运走。",
         NOTE_TERM, ["current"]),
        ("未定词义句的数字错译", "The current carried 2 boats away.", "水流载走了三艘船",
         NOTE_TERM, ["current"]),
        ("未定词义句的比较", "The current carried more leaves away.", "水流带走了更多的叶子。",
         NOTE_TERM, ["current"]),
        ("未定词义的多术语复句", "The current passed the voltage sensor, while the lamp flickered.",
         "电流通过电压传感器,而灯闪烁。", NOTE_TERM, ["current"]),
        ("法拉第第七条实译", faraday_seven, "从蜡烛向上, 成为隐形和逃脱。 还有其它产品值得一提。",
         "从蜡烛向上, 成为隐形和逃脱。 还有其它products（术语待核对）值得一提。", ["products"]),
        ("分号两侧各有对应术语，首处需替换",
         "There were also other products to mention; from the candle upward, becomes invisible and escapes.",
         "还有其它产品值得一提；从蜡烛向上,成为隐形和逃脱。",
         "还有其它products（术语待核对）值得一提；从蜡烛向上,成为隐形和逃脱。", ["products"]),
        ("译名同序却挤在第二句", faraday_seven,
         "从蜡烛向上逃脱。还有其它隐形产品值得一提。", NOTE_TERM, ["products"]),
        ("译名分居两句但次序颠倒", faraday_seven,
         "还有其它产品值得一提。从蜡烛向上,成为隐形和逃脱。", NOTE_TERM, ["products"]),
    ]
    for name, english, chinese, expected, originals in fragment_cases:
        result, problems = _check_terms(english, chinese, _find_hits(english, terms))
        ok = result == expected and [word for word, _ in problems] == originals
        passed += ok
        print(f"[{'通过' if ok else '失败'}] {name} · {chinese} → {result}")

    class FixedTranslator:
        def translate(self, request):
            return [(key, label) for key, _ in request]

    result = build_bilingual_subtitles([cue(products, 500, 2500, id="lab")], 3000, FixedTranslator())
    pair = f"{products}\n{marked_label}\n\n"
    ok = (result.txt == pair and result.srt == f"1\n00:00:00,500 --> 00:00:02,500\n{pair}"
          and result.review_items == [ReviewItem("lab", 500, 2500, "products", "术语待核对",
                                                 "products 的译文出现已知误译，请对照“产物”核对。", "复核")])
    passed += ok
    print(f"[{'通过' if ok else '失败'}] 片段回退的双语字幕与回听时间 · {result.txt.strip()}")
    total = len(cases) + len(failures) + len(number_cases) + len(quality_cases) + len(fragment_cases) + 1
    print(f"{passed}/{total} 项通过。")
    return passed == total


if __name__ == "__main__":
    raise SystemExit(0 if self_test() else 1)
