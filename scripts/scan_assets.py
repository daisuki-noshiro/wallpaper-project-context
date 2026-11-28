"""Inventory actual project files. Approval, coordinates and ownership are separate."""
import hashlib
import re
from collections import Counter
from pathlib import Path

from PIL import Image

from common import (MEDIA, REPO, STATES, STATUS, cli, configuration, digest, keep_name, read, utc, within, write)

REG = REPO/"assets/ASSET_REGISTRY.json"
ANNOTATIONS = REPO/"assets/ANNOTATIONS.json"
TASK = re.compile(r"T\d\d(?:_T\d\d|_\d+)?")

def safe_text(s, root):
    if not isinstance(s,str):
        return s
    s = re.sub(re.escape(str(root)), "", s, flags=re.I).replace("\\","/")
    s = re.sub(r'https?://[^\s<>`；，”）]+', '[URL removed]', s)
    s = re.sub(r'(?i)(?:[A-Z]:/|file:///)[^；，、\n）`]+', '[external local source]',s)
    if UNSAFE_VALUE.search(s):
        return "[local detail omitted]"
    return s.strip("/")

UNSAFE_VALUE = re.compile(r"(?i)(ghp_|github_pat_|x-amz-|bearer\s|authorization:|[\w.+-]+@[\w.-]+\.[a-z]{2,})")

def file_inventory(base, prefix=""):
    for p in sorted(base.rglob("*")):
        name=p.relative_to(base).as_posix()
        if not keep_name(name) or not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(base):
            continue
        yield prefix+name,p

def role(name):
    p=Path(name)
    pieces=p.parts
    if p.suffix.lower()==".py": return "tool"
    if p.suffix.lower() in {".aep",".psd",".tex",".dxs"} or name.startswith("@engine/"): return "engine_or_authoring"
    if name.startswith("03_Preview/"): return "preview"
    if "Masks" in pieces or "mask" in p.stem.lower(): return "mask"
    if "Model" in pieces: return "model_evidence"
    if p.suffix.lower() in {".gif",".mp4",".webm"}: return "motion"
    if "Patches" in pieces: return "backing"
    if "Renders" in pieces: return "render"
    if name.startswith(("05_Review/","Review/")): return "review"
    if p.suffix.lower() in MEDIA: return "image"
    return "record"

def image_info(p):
    if p.suffix.lower() not in MEDIA or (p.suffix.lower()==".txt"):
        return {}
    try:
        with Image.open(p) as im:
            has_alpha = "A" in im.getbands() or "transparency" in im.info
            alpha = im.convert("RGBA").getchannel("A") if has_alpha else None
            return {"dimensions":list(im.size),"mode":im.mode,"has_alpha":has_alpha,
                    "alpha_bbox":list(alpha.getbbox()) if alpha and alpha.getbbox() else None,
                    "alpha_extrema":list(alpha.getextrema()) if alpha else None,
                    "frames":getattr(im,"n_frames",1)}
    except OSError:
        return {"image_read_error":True}

def collect(root,engine,m):
    curated=read(ANNOTATIONS)
    canonical={entry["path"]:entry for entry in m["items"]}
    compatible={i["legacy_path"]:i for i in m["items"] if i.get("legacy_path") and i["status"]=="正式可用"}
    linked={i["path"]:i["sha256"] for i in m.get("related_files",[])}
    engines={}
    if engine:
        engines["@engine/scene.json"]=m["native_engine"]["scene_sha256"]
        for obj in m["native_engine"].get("objects",{}).values():
            engines.update({"@engine/"+Path(p.replace("\\","/")).as_posix():h for p,h in zip(obj["chain"],obj["hashes"])})
    inputs=list(file_inventory(root))
    if engine: inputs += list(file_inventory(engine,"@engine/"))
    rows={}
    for name,p in inputs:
        stat=p.stat()
        file_sha=digest(p)
        manifest=canonical.get(name)
        evidence=curated.get(name,{})
        kind=role(name)
        state="unknown"
        basis="found locally; individual acceptance unresolved"
        if name.startswith(("03_Preview/Thumbnails/","自动保存/")) or "/Analysis/" in name and kind in {"image","preview"}:
            state,basis="temporary","generated thumbnail, autosave or analysis image"
        if name.startswith("03_Preview/") and kind=="preview":
            state,basis="temporary","generated browsing or review derivative; owned by source assets"
        if name.startswith("06_Archive/") and kind=="review":
            state,basis="historical","historical review evidence"
        if name.startswith("05_Review/") and kind=="review":
            state,basis="historical","locally retained review evidence; approval checked separately"
        if name.startswith("02_Workspace/") and kind=="mask":
            task=Path(name).parts[1]
            if (root/"05_Review"/f"{task}_report.md").is_file():
                state,basis="historical","documented task mask evidence; authority depends on report and actual edit mask"
        if engines.get(name)==file_sha or linked.get(name)==file_sha and kind=="engine_or_authoring":
            state,basis="adopted","verified native/reference hash; independent engine lifecycle"
        if name in compatible and file_sha==compatible[name]["sha256"]:
            state,basis="adopted","byte-identical compatibility copy"
        if manifest:
            state,basis=STATUS.get(manifest["status"],"unknown"),"project manifest"
        if evidence.get("status"):
            state,basis=evidence["status"],evidence["basis"]
        assert state in STATES
        identity=manifest["id"] if manifest else "local-"+hashlib.sha256(name.encode()).hexdigest()[:20]
        phase=next((x for x in Path(name).parts if TASK.fullmatch(x)),None)
        row={"asset_id":identity,"name":p.name,"path":name,"kind":kind,"status":state,"status_basis":basis,
             "phase":phase,"file_bytes":stat.st_size,"sha256":file_sha,"updated_utc":utc(stat.st_mtime),
             "present":True,**image_info(p)}
        if manifest:
            review=evidence.get("reviews",[])
            row.update(name=manifest["name"],version=manifest.get("version"),phase=manifest.get("edition",phase),
                       manifest_status=manifest["status"],expected_sha256=manifest["sha256"],
                       expected_dimensions=manifest["size"],offset=manifest["offset"],category=manifest["category"],
                       source=safe_text(manifest.get("source"),root),stack=safe_text(manifest.get("stack"),root),
                       known_issues=safe_text(manifest.get("known_issues"),root),reviews=review)
        if name in engines or name in linked:
            row["expected_sha256"]=engines.get(name,linked.get(name))
        if name in compatible:
            row["compatibility_for"]=compatible[name]["id"]
            row["expected_sha256"]=compatible[name]["sha256"]
        for key,val in evidence.items():
            if key not in ("status","basis"):
                row[key]=val
        row.setdefault("version",phase)
        for key in ("source","stack","known_issues","reviews","previews","dependencies","canvas","crop"):
            row.setdefault(key,[] if key in {"reviews","previews","dependencies"} else None)
        row["may_modify_in_place"]=False if state in {"source","frozen","adopted","candidate","historical","retired"} else None
        if manifest or "offset" in row:
            derive_coordinate(row)
        if "dimensions" in row or kind in {"review","preview","render"}:
            if phase and not row["reviews"] and (root/"05_Review"/f"{phase}_report.md").is_file():
                row["reviews"]=[f"05_Review/{phase}_report.md"]
        rows[name]=row
    for name in (canonical.keys()|curated.keys()|engines.keys()|linked.keys()) - rows.keys():
        if name in curated and curated[name].get("optional"): continue
        if name in canonical or name in engines:
            raise ValueError("Expected path missing: "+name)
    return rows

def derive_coordinate(row):
    size=row.get("dimensions")
    if not size: return
    if row.get("canvas") is None:
        if size==[5120,2884]: row["canvas"]=size
        elif row.get("category")=="Environment" or size==[3840,2160]:
            row["canvas"]=[3840,2160]
    origin=row.get("offset")
    if origin and row.get("coordinate_space")!="scaled_mask":
        row["crop"]=[*origin,origin[0]+size[0],origin[1]+size[1]]

def generated(rows,previous,m):
    records=[]
    by_id={record["asset_id"]:record["path"] for record in rows.values()}
    for key,value in previous.items():
        if key not in rows:
            removed={**value,"present":False}
            if value["asset_id"] in by_id:
                removed["moved_to"]=by_id[value["asset_id"]]
                removed["original_asset_id"]=value["asset_id"]
                removed["asset_id"]="former-"+hashlib.sha256(key.encode()).hexdigest()[:20]
            records.append(removed)
    records.extend(rows.values())
    records.sort(key=lambda r:r["path"])
    if len({r["asset_id"] for r in records})!=len(records):
        raise ValueError("Asset IDs are not unique; reconcile a moved authoritative file before syncing")
    count=Counter(r["status"] for r in rows.values())
    return {"project_stage":m["stage"],"scope":"project plus verified local Wallpaper Engine mount; file names are relative",
            "statuses":dict(sorted(count.items())),"files_present":len(rows),
            "images_present":sum("dimensions" in r for r in rows.values()),"files":records}

def main():
    p=cli(__doc__)
    p.add_argument("--dry-run",action="store_true")
    a=p.parse_args()
    root,engine,m=configuration(a.config)
    rows=collect(root,engine,m)
    prior={r["path"]:r for r in read(REG)["files"]} if REG.exists() else {}
    if not a.dry_run:
        write(REG,generated(rows,prior,m))
    print(f"{len(rows)} files; {sum('dimensions' in i for i in rows.values())} image files")

if __name__=="__main__":
    main()
