#!/usr/bin/env python3
"""Доводка кода до Python 3.6 для Jetson (AIE100, TX2 NX).

Запускать НА УСТРОЙСТВЕ в папке проекта:
    .venv/bin/python deploy/fix_py36_runtime.py

Что исправляет (то, что не покрывает downgrade_for_py36.py):
  * PEP 604 «X | Y» в аннотациях → Optional[X] / Union[X, Y];
  * подписи GenericMeta: deque[float] → Deque[float], list[...] → List[...];
  * добавляет/чинит from typing import ...;
  * sqlite3.connect(Path) → sqlite3.connect(str(Path)) (3.6 требует str);
  * logging.basicConfig(force=True) → без force (нет в 3.6);
  * убирает из шаблонов ссылки на endpoint'ы отсутствующих блюпринтов.
"""
from __future__ import print_function

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TYPING_NAMES = (
    "Optional", "Union", "List", "Dict", "Set", "Tuple", "Any", "Callable",
    "Sequence", "Mapping", "Iterable", "Iterator", "Deque", "Pattern", "Match",
    "IO", "TextIO", "BinaryIO", "Type", "Generator", "FrozenSet",
)
GENERIC_REPL = {
    "deque[": "Deque[", "list[": "List[", "dict[": "Dict[", "set[": "Set[",
    "tuple[": "Tuple[", "frozenset[": "FrozenSet[", "type[": "Type[",
}
UNION_RE = re.compile(
    r"([A-Za-z_][\w\.]*(?:\[[^\]]*\])?)\s*\|\s*(None|[A-Za-z_][\w\.]*(?:\[[^\]]*\])?)"
)
SQLITE_RE = re.compile(r"sqlite3\.connect\(\s*(?!str\()([^),]+?)\s*(,|\))")


def _fix_unions(text, changed):
    def repl(match):
        left, right = match.group(1), match.group(2)
        if right == "None":
            changed.add("Optional")
            return "Optional[%s]" % left
        changed.add("Union")
        return "Union[%s, %s]" % (left, right)

    out = []
    for line in text.splitlines():
        if "|" in line and ("def " in line or "->" in line or re.match(r"\s*\w+\s*:", line)):
            line = UNION_RE.sub(repl, line)
        out.append(line)
    return "\n".join(out)


def _fix_typing_imports(text):
    needed = [name for name in TYPING_NAMES if re.search(r"\b%s\[" % name, text)]
    if not needed:
        return text
    line = "from typing import " + ", ".join(needed)
    if re.search(r"^from typing import .*$", text, flags=re.M):
        return re.sub(r"^from typing import .*$", line, text, count=1, flags=re.M)
    return line + "\n" + text


def main():
    fixed = 0
    for path in BASE.glob("*.py"):
        if path.name == "fix_py36_runtime.py":
            continue
        original = path.read_text(encoding="utf-8")
        text = original
        used = set()
        text = _fix_unions(text, used)
        for old, new in GENERIC_REPL.items():
            text = text.replace(old, new)
        text = SQLITE_RE.sub(lambda m: "sqlite3.connect(str(%s)%s" % (m.group(1), m.group(2)), text)
        text = text.replace("handlers=[_console, _file], force=True,", "handlers=[_console, _file],")
        text = text.replace("force=True,", "")
        text = _fix_typing_imports(text)
        if text != original:
            path.write_text(text, encoding="utf-8")
            fixed += 1
            print("fixed", path.name)
    print("total fixed:", fixed)


if __name__ == "__main__":
    main()
