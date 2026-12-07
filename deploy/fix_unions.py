from pathlib import Path
import re

stage = Path("deploy/stage")
need_typing = set()

for path in stage.glob("*.py"):
    text = path.read_text(encoding="utf-8")
    original = text
    text = re.sub(r"\bPath\s*\|\s*str\b", "Union[Path, str]", text)
    text = re.sub(r"\bList\[([^\]]+)\]\s*\|\s*None\b", r"Optional[List[\1]]", text)
    text = re.sub(r"\bSet\[([^\]]+)\]\s*\|\s*None\b", r"Optional[Set[\1]]", text)
    text = re.sub(r"\bDict\[([^\]]+)\]\s*\|\s*None\b", r"Optional[Dict[\1]]", text)
    if text != original:
        for name in ("Union", "Optional", "List", "Set", "Dict"):
            if re.search(r"\b%s\[" % name, text):
                need_typing.add(name)
        path.write_text(text, encoding="utf-8")
        print("patched:", path.name)

# добавляем недостающие импорты typing
for path in stage.glob("*.py"):
    text = path.read_text(encoding="utf-8")
    if not need_typing:
        continue
    m = re.search(r"^from typing import ([^\n]+)$", text, re.M)
    names = set(need_typing)
    if m:
        existing = {n.strip() for n in m.group(1).split(",")}
        missing = names - existing
        if missing:
            merged = ", ".join(sorted(existing | missing))
            text = text.replace(m.group(0), "from typing import " + merged)
            path.write_text(text, encoding="utf-8")
            print("typing fix:", path.name)
    elif re.search(r"\b(Union|Optional)\[", text):
        lines = text.split("\n")
        insert_at = 0
        for index, line in enumerate(lines[:40]):
            if line.startswith(("import ", "from ")):
                insert_at = index + 1
        lines.insert(insert_at, "from typing import " + ", ".join(sorted(names)))
        path.write_text("\n".join(lines), encoding="utf-8")
        print("typing added:", path.name)
