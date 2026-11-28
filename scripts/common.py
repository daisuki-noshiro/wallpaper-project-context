"""Shared project path, metadata and JSON helpers."""
import hashlib
import json
import re
from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
UNSAFE_NAME = re.compile(r"(?i)(api.?key|credential|secret|token|password|cookie|codex.clipboard|private.?key|\.env(?:\.|$))")
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".tif", ".tiff", ".bmp"}
SKIP = {".git", "__pycache__", "node_modules", ".venv", ".pytest_cache"}
STATUS = {
    "正式可用":"frozen", "候选待审核":"candidate", "废弃":"retired",
    "历史归档":"historical", "历史承接基准":"historical", "历史检查参考":"historical",
    "历史继承参考":"historical", "备用参考":"historical", "备用子素材":"historical",
}
STATES = {"source", "frozen", "adopted", "candidate", "retired", "historical", "temporary", "unknown"}

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    temp = path.with_suffix(path.suffix + ".pending")
    temp.write_text(content, encoding="utf-8", newline="\n")
    temp.replace(path)

def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle,"sha256").hexdigest()

def utc(ts):
    return datetime.fromtimestamp(ts,timezone.utc).isoformat()

def cli(help_text):
    parser = ArgumentParser(description=help_text)
    parser.add_argument("--config",type=Path,default=REPO/"config.local.json",
                        help="Untracked local JSON. Relative paths are relative to this file.")
    return parser

def configuration(path):
    p=path.resolve()
    raw=read(p)
    root=(p.parent/raw["project_root"]).resolve(strict=True)
    manifest=read(root/"manifest.json")
    native=raw.get("engine_root") or manifest.get("native_engine",{}).get("project")
    engine=(p.parent/native).resolve(strict=True) if native else None
    if not (root/"00_Source/master_C.png").is_file():
        raise ValueError("Configured project is missing its C master")
    if engine and not (engine/"scene.json").is_file():
        raise ValueError("Configured engine root is missing scene.json")
    return root,engine,manifest

def within(root, name):
    if root is None or name.startswith("/") or "\\" in name or ":" in name or ".." in Path(name).parts:
        raise ValueError("Unsafe or unavailable registered path")
    result=root/name
    if not result.resolve().is_relative_to(root):
        raise ValueError("Path escapes configured root")
    return result

def from_ref(root,engine,name):
    return within(engine,name[8:]) if name.startswith("@engine/") else within(root,name)

def keep_name(rel):
    return all(part not in SKIP and not part.startswith(".") and not UNSAFE_NAME.search(part)
               and not any(x in part for x in ("@","?",":","\n","\r"))
               for part in rel.split("/"))
