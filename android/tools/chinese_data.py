"""Makes core/src/main/resources/chinese/*: what the app needs to split Chinese into words, like the desktop's rjieba.

The dictionary and the model for unknown words come from jieba (https://github.com/fxsjy/jieba, MIT), the simplified
characters from OpenCC (https://github.com/BYVoid/OpenCC, Apache 2.0).

    pip install jieba==0.42.1 opencc
    python chinese_data.py
"""

import gzip
import importlib.util
from pathlib import Path


def package(name: str) -> Path:
    return Path(importlib.util.find_spec(name).origin).parent


FOLDER = Path(__file__).parent.parent / "core/src/main/resources/chinese"
FOLDER.mkdir(parents=True, exist_ok=True)
jieba, opencc = package("jieba"), package("opencc")

words = [line.split(" ")[:2] for line in (jieba / "dict.txt").read_text("utf-8").splitlines()]
words.sort(key=lambda item: item[0].encode())  # the app halves the list to find a word
data = "".join(f"{word}\t{count}\n" for word, count in words)
(FOLDER / "words.txt.gz").write_bytes(gzip.compress(data.encode(), 9, mtime=0))

model: dict = {}
exec((jieba / "finalseg/prob_emit.py").read_text("utf-8"), model)
chances = model["P"]
characters = sorted(set().union(*chances.values()))
lines = [character + "".join(f"\t{chances[state][character]:.4f}" if character in chances[state] else "\t" for state in "BMES")
         for character in characters]
(FOLDER / "unknown.txt.gz").write_bytes(gzip.compress("\n".join(lines).encode(), 9, mtime=0))

pairs = [line.split("\t") for line in (opencc / "dictionary/TSCharacters.txt").read_text("utf-8").splitlines() if "\t" in line]
simple = [(old, new.split(" ")[0]) for old, new in pairs]
(FOLDER / "simplified.txt").write_text("".join(old + new for old, new in simple if old != new and len(old) == len(new) == 1 and max(old + new) <= "\uffff"), "utf-8")
print(len(words), "words,", len(characters), "characters,", len(simple), "simplified")
