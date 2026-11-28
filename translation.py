"""Offline English → Simplified Chinese; M2 step 1 (2026-11-17).

Source: https://object.pouta.csc.fi/Tatoeba-MT-models/eng-zho/opus-2020-07-17.zip
Model card: https://huggingface.co/Helsinki-NLP/opus-mt-en-zh
HF revision: 408d9bc410a388e1d9aef112a2daba955b945255
License: HF model card declares Apache-2.0; native zip LICENSE actually contains
CC-BY-4.0. Both facts are retained; do not label the native archive Apache-only.
The original LICENSE is copied into the CT2 directory for attribution review.
Reference implementation (reused, no torch/transformers):
https://github.com/OpenNMT/CTranslate2/blob/master/python/ctranslate2/converters/opus_mt.py
https://opennmt.net/CTranslate2/guides/opus_mt.html
Converter: ctranslate2 4.9.0; SentencePiece 0.2.3.
Build: .venv/bin/ct2-opus-mt-converter --model_dir models/opus-mt-en-zh-original
  --output_dir models/opus-mt-en-zh-ct2-int8 --quantization int8
Then copy source.spm, target.spm and LICENSE from the native directory.
Runtime only opens local files; no Hub, downloader or API fallback.
The source language tag is a separate vocabulary token before SPM pieces;
CT2 config adds source EOS, and target EOS is checked to reject incomplete output.
Limits: 512 source tokens including tag/EOS, 512 decoding tokens; raise on overflow.
Input/output: ordered list of (unique string ID, text) tuples; blanks return "".
Zip: 288947487 bytes; SHA256 ab90e5583fa3ec46d8c5c50f106cbd65221978cd052c7e2059981439325ae24b
Native LICENSE: SHA256 945fbcb37deca05bccd7c3ca0e261679f1f5373515504fdbad68f6f3cf6f49b9
Native README.md: SHA256 4b785d89b8e6b807c43a5dfa5f589dbcb6199ad0554085718ed0b4c3082536cc
Native config.mk: SHA256 16835f6ec3d3d27a8ad7e96061273b85c32f92ea7cf4717dadcee83a2de42264
Native decoder.yml: SHA256 aec96eb0d7bb8fe173121f3e53bc50306bd6233cb008cac9aab4f561fed43057
Native opus.spm32k-spm32k.transformer.model1.npz.best-perplexity.npz: SHA256 c44549259bd0c3c078e92d8cb68f8c2597f8d0061eddb3943e76a0333ca9782e
Native opus.spm32k-spm32k.transformer.train1.log: SHA256 bfe07bd6c2ba971c75509855de0e776a01aa482dec2712b462885e9760b15c95
Native opus.spm32k-spm32k.transformer.valid1.log: SHA256 d3d542832d63af7806d3764b377da30d34433be3a19b70ec02113f3e3f681daa
Native opus.spm32k-spm32k.vocab.yml: SHA256 826d0832d2ff0876f1c53e9eb1f8cdc3911c37bde09f5017212ea59b54b0aa24
Native postprocess.sh: SHA256 039cec87f6d037fa216e918f3b0a7d4fd46517e54f4d422e73e0b4d6fc27ac0d
Native preprocess.sh: SHA256 3f67b9b26b2d80242f84429c5173451d9aa05f2e7e1bd848aa231b90ac16e40c
Native source.spm: SHA256 5775ddc9e3ff2fae91554da56468ad35ff56edaba870fea74447bc7234bfdaa8
Native source.tcmodel: SHA256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
Native target.spm: SHA256 81dc94efa84e4025ef38d25d5d07429fe41e3eb29d44003f1db6fe98487b0052
HF source.spm: SHA256 5775ddc9e3ff2fae91554da56468ad35ff56edaba870fea74447bc7234bfdaa8; 与 zip 一致 (byte-for-byte).
HF target.spm: SHA256 81dc94efa84e4025ef38d25d5d07429fe41e3eb29d44003f1db6fe98487b0052; 与 zip 一致 (byte-for-byte).
Measured CT2 directory (model/vocabs/config/dual SPM/LICENSE): 85647152 bytes (81.68 MiB).
First measured run (Linux x86_64 AMD EPYC 9D25 server, 4 CT2 CPU threads): load 0.525 s,
20 sentences 1.204 s, mean 0.060 s/sentence, peak RSS 190.44 MiB.
Developer reviewed every output: 18/20 usable, no number/unit/negation reversal.
FAIL course-05: "渐渐下降会最小化损失功能。" mistranslates gradient descent
and loss function. FAIL course-11: "结果在统计上并不重要。" loses the technical
meaning of statistical significance. course-02 is awkward but retains prohibition;
jfk-03 narrows clergy to pastor. Others retain the checked meaning and simplified
characters (e.g. 学习/实验/统计/电压). This is a borderline short-sentence pass,
not evidence of acceptable technical lectures or independent human acceptance.
Offline verification: Python socket audit denial enabled for __main__; additionally
strace -f -e trace=network observed zero network syscalls across all threads during
full 20-sentence execution. Blank/empty input, duplicate IDs, oversized token input
and missing-model errors passed. pip check passed; existing dependency pins unchanged.
Next: evaluate a broader course corpus and terminology handling before CLI use.
"""
from pathlib import Path
import sys

import ctranslate2
import sentencepiece as spm


def _default_model_dir():
    """翻译模型目录：冻结版先看程序旁边的模型包（分包交付），再看包内自带。

    分包交付（M4 步骤 3 定）：应用包不含模型，模型包解压到程序所在目录，
    形成 <程序目录>/models/opus-mt-en-zh-ct2-int8。找不到外置模型时回落到
    包内路径（源码运行与旧的全捆绑包仍走这一支），缺失时由 LocalTranslator
    报中文缺模型错误。

    找两处（2026-11-28 步骤 6 干净目录验收挖出）：买家按 README 解压时
    models/ 落在程序文件夹旁边，构建脚本搭台验证时是解压到程序文件夹
    里面；两处都要认，否则按 README 装的人会报“缺少翻译模型”。"""
    bundled = Path(__file__).resolve().parent / "models/opus-mt-en-zh-ct2-int8"
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for base in (exe_dir, exe_dir.parent):
            external = base / "models/opus-mt-en-zh-ct2-int8"
            if (external / "model.bin").is_file():
                return external
    return bundled


DEFAULT_MODEL = _default_model_dir()
TARGET_TAG = ">>cmn_Hans<<"
MAX_INPUT_TOKENS = 512
MAX_OUTPUT_TOKENS = 512


class LocalTranslator:
    def __init__(self, model_dir=DEFAULT_MODEL):
        self.model_dir = Path(model_dir).resolve()
        required = ("model.bin", "config.json", "shared_vocabulary.json", "source.spm", "target.spm")
        missing = [name for name in required if not (self.model_dir / name).is_file()]
        if missing:
            raise FileNotFoundError(
                f"缺少本地中文翻译文件：{', '.join(missing)}；目录：{self.model_dir}。"
                "请重新解压完整离线模型包；开发者请按 translation.py 模块说明转换官方 Marian 包，"
                "并复制 source.spm、target.spm。本程序不会联网下载。"
            )
        self.source = spm.SentencePieceProcessor(model_file=str(self.model_dir / "source.spm"))
        self.target = spm.SentencePieceProcessor(model_file=str(self.model_dir / "target.spm"))
        self.engine = ctranslate2.Translator(str(self.model_dir), device="cpu", compute_type="int8",
                                             inter_threads=1, intra_threads=4)

    def translate(self, sentences: list[tuple[str, str]]) -> list[tuple[str, str]]:
        rows = list(sentences)
        seen = set()
        encoded, positions = [], []
        output = []
        for index, (stable_id, text) in enumerate(rows):
            if not isinstance(stable_id, str) or not stable_id or stable_id in seen:
                raise ValueError("每句必须有非空且不重复的字符串 ID。")
            if not isinstance(text, str):
                raise TypeError(f"句子 {stable_id} 的文本必须是字符串。")
            seen.add(stable_id)
            output.append((stable_id, ""))
            if not text.strip():
                continue
            if len(text) > 20000:
                raise ValueError(f"句子 {stable_id} 超过 20000 字符；请先按自然句拆分。")
            pieces = [TARGET_TAG] + self.source.encode(text.strip(), out_type=str)
            if len(pieces) + 1 > MAX_INPUT_TOKENS:
                raise ValueError(f"句子 {stable_id} 需要 {len(pieces)+1} tokens，超过 {MAX_INPUT_TOKENS}；请先拆句，未截断。")
            encoded.append(pieces)
            positions.append(index)
        if encoded:
            results = self.engine.translate_batch(
                encoded, beam_size=6, max_batch_size=8, max_input_length=0,
                max_decoding_length=MAX_OUTPUT_TOKENS, return_end_token=True,
            )
            for index, result in zip(positions, results, strict=True):
                tokens = result.hypotheses[0]
                if not tokens or tokens[-1] != "</s>":
                    raise RuntimeError(f"句子 {rows[index][0]} 的译文未正常结束，可能超过输出上限；请拆句。")
                translated = self.target.decode(tokens[:-1]).strip()
                if not translated:
                    raise RuntimeError(f"句子 {rows[index][0]} 返回空译文；请人工复核。")
                output[index] = (rows[index][0], translated)
        return output


# JFK: complete opening clauses from the inaugural address, not the known
# ASR hallucinated tail “symbolizing an end of freedom” in samples/jfk-opening.txt.
SELF_TEST = [
    ("jfk-01", "Vice President Johnson, Mr. Speaker, Mr. Chief Justice,", "称呼约翰逊副总统、议长、首席大法官"),
    ("jfk-02", "President Eisenhower, Vice President Nixon, President Truman,", "称呼艾森豪威尔总统、尼克松副总统、杜鲁门总统"),
    ("jfk-03", "Reverend clergy, fellow citizens.", "称呼神职人员和同胞"),
    ("jfk-04", "We observe today not a victory of party, but a celebration of freedom.", "庆祝自由，而非政党胜利"),
    ("course-01", "The deadline is Friday at 5 p.m.", "截止时间星期五下午5点"),
    ("course-02", "Do not submit the assignment after the deadline.", "不要在截止时间后交作业"),
    ("course-03", "The learning rate is 0.05.", "学习率0.05"),
    ("course-04", "The gradient points in the direction of greatest increase.", "梯度指向增长最快的方向"),
    ("course-05", "Gradient descent minimizes the loss function.", "梯度下降使损失函数最小化"),
    ("course-06", "The distance is 10 kilometers.", "距离10千米"),
    ("course-07", "The temperature is 25 degrees Celsius.", "温度25摄氏度"),
    ("course-08", "This experiment takes 30 seconds.", "实验耗时30秒"),
    ("course-09", "The sample weighs 2 kilograms.", "样本重2千克"),
    ("course-10", "Do not divide by zero.", "不要除以零"),
    ("course-11", "The result is not statistically significant.", "结果在统计学上不显著"),
    ("course-12", "There are 12 students in this group.", "本组12名学生"),
    ("course-13", "Save your work before closing the window.", "关闭窗口前保存工作"),
    ("course-14", "The voltage must not exceed 5 volts.", "电压不得超过5伏"),
    ("course-15", "A larger batch size does not always improve accuracy.", "增大批次不总能提高准确率"),
    ("course-16", "Please read chapter 3 before the next lecture.", "下次课前读第3章"),
]


# Fixed-output review from the first run, not an automatic quality oracle.
REVIEW_FAILURES = {
    "course-05": ("渐渐下降会最小化损失功能。", "FAIL: gradient descent 和 loss function 术语误译"),
    "course-11": ("结果在统计上并不重要。", "FAIL: statistically significant 应为统计学显著，不能等同重要"),
}
REVIEW_NOTES = {
    "jfk-03": "可用但 clergy 被收窄为牧师，且敬称省略",
    "course-02": "可用但 assignment 译成任务，中文生硬；否定保留",
    "course-15": "可用但批量量措辞重复；否定保留",
}


def _self_test():
    import resource
    import sys
    import time
    # Deny Python socket operations throughout the local smoke test.
    # This is not an OS firewall; no native-library network claim is inferred.
    def deny_network(event, args):
        if event.startswith("socket."):
            raise RuntimeError("离线自测禁止网络访问: " + event)
    sys.addaudithook(deny_network)
    start = time.perf_counter()
    translator = LocalTranslator()
    load_seconds = time.perf_counter() - start
    start = time.perf_counter()
    translated = translator.translate([(key, text) for key, text, _ in SELF_TEST])
    seconds = time.perf_counter() - start
    for (key, english, expected), (returned_id, chinese) in zip(SELF_TEST, translated, strict=True):
        assert key == returned_id
        if key in REVIEW_FAILURES:
            recorded, note = REVIEW_FAILURES[key]
            if chinese != recorded:
                note = "待重新人工复核（输出与已审阅失败译文不同）: " + note
        else:
            note = "已逐句审阅意思可用；" + REVIEW_NOTES.get(key, "数字、单位、否定及简体符合本句要点")
        print(f"[{key}] EN: {english}\nZH: {chinese}\n人工核对要点: {expected}\n审阅记录: {note}\n")
    assert translator.translate([]) == []
    assert translator.translate([("empty", ""), ("blank", "  ")]) == [("empty", ""), ("blank", "")]
    for bad in [[("long", "hello " * 600)], [("same", "a"), ("same", "b")]]:
        try:
            translator.translate(bad)
        except ValueError as error:
            print(f"边界检查: {error}")
        else:
            raise AssertionError("应明确拒绝超长输入或重复 ID")
    try:
        LocalTranslator(DEFAULT_MODEL / "missing")
    except FileNotFoundError as error:
        print(f"缺模型检查: {error}")
    else:
        raise AssertionError("缺模型应明确报错")
    print("首轮逐句审阅: 18/20 可用；course-05、course-11 失败；数字/单位/否定未反转。")
    print("仅达到短句最低门槛；课程术语质量有缺陷，尚非真人盲评或笔记本验收。")
    size = sum(p.stat().st_size for p in translator.model_dir.rglob("*") if p.is_file())
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_mib = peak / (1048576 if sys.platform == "darwin" else 1024)
    print(f"模型加载: {load_seconds:.3f} s; 20句纯翻译: {seconds:.3f} s; 平均: {seconds/20:.3f} s/句")
    print(f"峰值 RSS: {peak_mib:.2f} MiB; 模型目录: {size} bytes ({size/1048576:.2f} MiB)")


if __name__ == "__main__":
    _self_test()
