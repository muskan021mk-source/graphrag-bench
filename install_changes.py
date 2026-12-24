"""Run once from the project root: python install_changes.py"""
import shutil
from pathlib import Path

if not Path("backend/api.py").exists():
    raise SystemExit("Run this in the graphrag-bench folder.")

backup = Path("_backup")
for src in Path("_update/files").rglob("*"):
    if src.is_file():
        dst = src.relative_to("_update/files")
        if dst.exists() and not (backup / dst).exists():
            (backup / dst).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, backup / dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

for src in Path("_update/if_missing").rglob("*"):
    dst = src.relative_to("_update/if_missing")
    if src.is_file() and not dst.exists():
        shutil.copy2(src, dst)
        print("Created", dst)

old = Path("app/app.py")
if old.exists():
    (backup / old).parent.mkdir(parents=True, exist_ok=True)
    shutil.move(old, backup / old)
    print("Removed app/app.py")

ignore = Path(".gitignore")
text = ignore.read_text(encoding="utf-8-sig")
add = [x for x in ("node_modules/", "app.db", "_backup/") if x not in text.split()]
ignore.write_text(text.rstrip() + "\n" + "".join(x + "\n" for x in add), encoding="utf-8")
shutil.rmtree("_update")
print("Done. Old files are in _backup/.")
