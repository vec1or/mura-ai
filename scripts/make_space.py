"""Собирает папку для Hugging Face Space (Docker) из рабочей копии.

Кладёт всё, что отслеживает git, плюс то, что в git не попадает, но нужно сайту:
тексты каталога Archaeology.kz (data/sources/arch_*.txt) и сохранённые ответы (data/cache/answers.json).
Учебники (tb_*) и сырые данные не копируются.

    python scripts/make_space.py ../mura-space
    cd ../mura-space && railway up --no-gitignore
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HEADER = """---
title: Mura AI
emoji: 📜
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 8000
pinned: false
short_description: History and culture of Kazakhstan, every claim with a quote
---

"""

ATTRIBUTION = """
## Sources and attribution

Monument descriptions are quoted from the catalogue of the **Margulan Institute of Archaeology**
(archaeology.kz, "Geography of Sacred Places of Kazakhstan", 2017). Every quote in an answer names
its author and links to the original page. Other sources: UNESCO Intangible Cultural Heritage and
World Heritage pages, Otrar State Archaeological Museum-Reserve, peer-reviewed articles.

Code: https://github.com/vec1or/mura-ai
"""


def main(out: Path) -> None:
    if out.exists():
        sys.exit(f"{out} уже существует — удалите папку или укажите другую")
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    paths = [p for p in files.decode("utf-8").split("\0") if p]
    paths += [str(p.relative_to(ROOT)) for p in (ROOT / "data" / "sources").glob("arch_*.txt")]
    paths.append("data/cache/answers.json")
    for rel in paths:
        src = ROOT / rel
        if not src.is_file():
            continue
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    # .gitignore не нужен сайту, а railway up по умолчанию не загружает то, что в нём перечислено
    (out / ".gitignore").unlink(missing_ok=True)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    (out / "README.md").write_text(HEADER + readme + ATTRIBUTION, encoding="utf-8")
    print(f"{len(paths)} файлов → {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve())
