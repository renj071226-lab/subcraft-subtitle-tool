# 无词时戳的保守基线。CLI 实际使用 faster-whisper 的词时戳，有可靠句界时拆分回退会更少。
# 样本只有 20 句短句，不能代表长视频的回退率。
# 分类计数与百分比并列的呈现方式参考 Translate Toolkit 的 pocount：
# https://github.com/translate/translate/blob/master/docs/commands/pocount.rst
from collections import Counter
import sys

from bilingual_subtitles import NOTE_TAIL, NOTE_TERM, build_bilingual_subtitles


KINDS = ("术语待核对", "拆分回退", "停留时长")


def main():
    try:
        from translation import LocalTranslator, SELF_TEST

        translator = LocalTranslator()
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        print("本地翻译模型加载失败。请用项目 .venv 运行，并检查 "
              "models/opus-mt-en-zh-ct2-int8 下的离线模型文件是否完整。",
              error, sep="\n", file=sys.stderr)
        return 1

    sentences = Counter()
    item_counts = Counter()
    affected_sentences = Counter()
    print("编号 | 英文 | 中文字幕 | 回退 / 复核标记")
    for key, english, _ in SELF_TEST:
        cue = dict(id=key, text=english, start_ms=0, end_ms=2400)
        result = build_bilingual_subtitles([cue], duration_ms=2700, translator=translator)
        chinese = " / ".join(c.chinese for c in result.cues)
        flags = []
        for marker, label in ((NOTE_TERM, "术语整句回退"), (NOTE_TAIL, "尾句整句回退")):
            if marker in chinese:
                sentences[label] += 1
                flags.append(label)

        items = result.review_items
        levels = {item.level for item in items}
        sentences["含任意复核项"] += bool(items)
        sentences["含复核级"] += "复核" in levels
        sentences["仅含提示级"] += levels == {"提示"}
        sentences["完全干净（无复核项）"] += not items

        kinds = [item.kind if item.kind in KINDS else "其他" for item in items]
        item_counts.update(kinds)
        affected_sentences.update(set(kinds))
        for item in items:
            flag = f"{item.level}·{item.kind}"
            if item.kind == "术语待核对":
                flag += f"（{item.original}）"
            flags.append(flag)
        print(key, english, chinese, "、".join(flags) or "无", sep=" | ")

    total = len(SELF_TEST)
    print(f"\n按句统计（共 {total} 句）")
    for label in ("术语整句回退", "尾句整句回退", "含任意复核项", "含复核级",
                  "仅含提示级", "完全干净（无复核项）"):
        count = sentences[label]
        print(f"{label}  {count}/{total}（{count / total:.0%}）")

    print(f"\n复核项分类（共 {sum(item_counts.values())} 项） | 项数 | 涉及句数")
    for kind in (*KINDS, "其他"):
        count = affected_sentences[kind]
        print(f"{kind} | {item_counts[kind]} | {count}/{total}（{count / total:.0%}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
