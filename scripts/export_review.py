"""Export one verified GPT delivery per task, or an explicit archival baseline."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

from common import MEDIA, REPO, cli, configuration, digest, from_ref, read, write
from scan_assets import TASK, REG

INDEXES = ("assets/ASSET_REGISTRY.json","assets/LAYER_COORDINATES.json",
           "assets/ASSET_DEPENDENCIES.json","reviews/REVIEW_INDEX.json",
           "context/CURRENT_STATE.md","context/LAYER_RELATIONS.md","context/SYNC_STATE.json",
           "assets/ANNOTATIONS.json","context/KNOWN_ISSUES.md")
SECTIONS = ("Review","Materials","Masks","Motion","AI","Context")
VIDEO = {".mp4",".webm",".mov"}

def choices(records,m,task,baseline,required=()):
    rows=[r for r in records if r["present"] and not r["path"].startswith("@engine/")]
    if baseline:
        picked={r["path"] for r in rows if r["path"].startswith(("00_Source/","01_Assets/"))
                and (r["status"] in {"frozen","source"} or r["path"].endswith("bouquet_hand_visible.png"))}
        picked.update(r["path"] for r in rows if r["status"] in {"adopted","candidate"} and r.get("category") in {"Base","Hair","Clothing","Accessories","Eyes","Bottle"})
        picked.update(r["path"] for r in rows if r["kind"]=="backing" and r["status"]=="historical")
        picked.update({"PROJECT_STATUS.md","Assets/Ocean/shore_wave_motion.json",
                       "03_Preview/Current_Composite.png","03_Preview/Candidate_Composite.png"})
    else:
        picked=set()
    if baseline:
        picked.update(r["path"] for r in rows if r["phase"]=="T06_2" and r["kind"]=="mask")
    picked.update(r["path"] for r in rows if r["phase"]==task and
                  r["kind"] in {"mask","backing","render","motion","preview"} and
                  not r["path"].startswith("03_Preview/Thumbnails/"))
    picked.update(r["path"] for r in rows if r["path"].startswith(f"02_Workspace/{task}/Candidates/")
                  and Path(r["path"]).suffix.lower()!=".zip")
    if baseline: picked.add("02_Workspace/T06_3/Renders/Static_T06_3_5K.png")
    for name in (f"05_Review/{task}_report.md",f"05_Review/{task}_verification.json"):
        if any(r["path"]==name for r in rows): picked.add(name)
    if not baseline and not picked:
        raise ValueError("No files found for this task")
    table={r["path"]:r for r in rows}
    for name in required:
        if name not in table or Path(name).suffix.lower()==".zip":
            raise ValueError("Required original must be indexed, present and a non-ZIP project file: "+name)
        picked.add(name)
    if baseline:
        todo=list(picked)
        while todo:
            for dep in table[todo.pop()]["dependencies"]:
                if dep in table and dep not in picked:
                    picked.add(dep)
                    todo.append(dep)
    return {name:table[name] for name in sorted(picked)}

def run(root,engine,m,task,out,baseline,required=()):
    registry=read(REG)
    members=choices(registry["files"],m,task,baseline,required)
    if out.resolve().is_relative_to(REPO) or out.resolve().is_relative_to(root):
        raise ValueError("Choose a separate local delivery folder outside the knowledge base and art project")
    if out.suffix.lower()!=".zip": raise ValueError("Expected a .zip destination")
    out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists(): raise FileExistsError(out)
    temp=out.with_suffix(".zip.pending")
    inventory={}
    with ZipFile(temp,"w",compression=ZIP_DEFLATED,compresslevel=3,allowZip64=False) as archive:
        for name,record in members.items():
            f=from_ref(root,engine,name)
            if digest(f)!=record["sha256"]: raise ValueError("Asset changed since snapshot: "+name)
            key="project/"+name
            inventory[key]={"bytes":record["file_bytes"],"sha256":record["sha256"],
                "asset_id":record["asset_id"],"version":record["version"],"path":name,
                **{field:record[field] for field in ("canvas","dimensions","offset","crop","has_alpha")
                   if field in record}}
            archive.write(f,key)
        for name in INDEXES:
            f=REPO/name
            if f.exists():
                key="context_snapshot/"+name
                inventory[key]={"bytes":f.stat().st_size,"sha256":digest(f)}
                archive.write(f,key)
        archive.writestr("SHA256SUMS.txt","".join(f'{r["sha256"]}  {n}\n' for n,r in sorted(inventory.items())))
        archive.writestr("CONTENTS.json",json.dumps(inventory,ensure_ascii=False,indent=2))
    with ZipFile(temp) as check:
        for entry,info in inventory.items():
            with check.open(entry) as member:
                if hashlib.file_digest(member,"sha256").hexdigest()!=info["sha256"]:
                    raise ValueError("Archive member hash mismatch: "+entry)
            assert check.getinfo(entry).file_size==info["bytes"]
        assert check.testzip() is None
    temp.replace(out)
    write(out.with_suffix(".contents.json"),{"package":out.name,"bytes":out.stat().st_size,"sha256":digest(out),
                                            "file_count":len(inventory),"files":inventory})

def categorized(project_name, task):
    p=Path(project_name)
    parts=p.parts
    suffix=p.suffix.lower()
    if project_name==f"05_Review/{task}_verification.json":
        return "verification.json"
    if suffix in VIDEO or suffix==".gif" or "Keyframes" in parts or "Motion" in parts:
        section="Motion"
    elif "Masks" in parts or p.stem.lower().endswith("_alpha"):
        section="Masks"
    elif "Model" in parts or "AI" in parts:
        section="AI"
    elif project_name in {"PROJECT_STATUS.md","manifest.json"} or suffix==".json" and "Renders" not in parts:
        section="Context"
    elif project_name.startswith(("03_Preview/","05_Review/")) or "Renders" in parts or "Annotation" in p.stem:
        section="Review"
    else:
        section="Materials"
    if parts[:2]==("02_Workspace",task):
        tail=parts[3:] if parts[2] in {"Masks","AI","Model","Renders","Motion","Annotations"} else parts[2:]
    elif parts[:3]==("03_Preview","Details",task):
        tail=parts[3:]
    elif parts[0]=="05_Review":
        tail=parts[1:]
    else:
        tail=parts
    return section+"/"+"/".join(tail)

def verify_gpt(path, inventory):
    with ZipFile(path) as archive, TemporaryDirectory(prefix="p00_gpt_verify_") as folder:
        dirs=[s+"/" for s in SECTIONS]
        expected=set(dirs)|set(inventory)|{"SHA256SUMS.txt","CONTENTS.json"}
        assert len(archive.namelist())==len(expected) and set(archive.namelist())==expected
        assert archive.testzip() is None
        archive.extractall(folder)
        verify_root=Path(folder)
        assert read(verify_root/"CONTENTS.json")==inventory
        sums="".join(f'{r["sha256"]}  {n}\n' for n,r in sorted(inventory.items()))
        assert (verify_root/"SHA256SUMS.txt").read_text(encoding="utf-8")==sums
        decoder=shutil.which("ffmpeg")
        for name,info in inventory.items():
            f=verify_root/name
            assert f.stat().st_size==info["bytes"] and digest(f)==info["sha256"], name
            if f.suffix.lower() in MEDIA:
                with Image.open(f) as im:
                    if f.suffix.lower()==".png":
                        assert im.format=="PNG",name
                    im.verify()
                with Image.open(f) as im:
                    im.load()
            elif f.suffix.lower() in VIDEO:
                if not decoder:
                    raise RuntimeError("FFmpeg is required to verify a delivery containing video")
                subprocess.run([decoder,"-nostdin","-v","error","-xerror","-i",str(f),
                                "-map","0:v:0","-f","null","-"],check=True)

def export_gpt(root,engine,m,task,required):
    rows=read(REG)["files"]
    table={r["path"]:r for r in rows if r["present"] and not r["path"].startswith("@engine/")}
    essentials={"00_Source/master_C.png","01_Assets/Base/base_no_bottle.png","PROJECT_STATUS.md",
                "manifest.json",f"05_Review/{task}_report.md",f"05_Review/{task}_verification.json"}
    picked=set(required)|essentials
    picked.update(r["path"] for r in table.values() if r["phase"]==task
                  and r["path"].startswith((f"02_Workspace/{task}/Candidates/",f"02_Workspace/{task}/Masks/",
                     f"02_Workspace/{task}/Renders/",f"03_Preview/Details/{task}/")))
    sources={}
    for name in sorted(picked):
        if name not in table:
            raise ValueError("Required GPT delivery file must be indexed and present: "+name)
        # Previously generated ZIPs may appear within indexed working folders.
        if Path(name).suffix.lower() in {".zip",".7z",".rar",".tar",".gz"}:
            raise ValueError("Archive cannot be nested in a GPT delivery: "+name)
        p=from_ref(root,engine,name)
        r=table[name]
        dest=categorized(name,task)
        if dest in sources:
            raise ValueError("Two project files map to "+dest)
        if digest(p)!=r["sha256"]:
            raise ValueError("Indexed bytes changed: "+name)
        sources[dest]=(p,{"bytes":r["file_bytes"],"sha256":r["sha256"],"source_path":name,
                          **{field:r[field] for field in ("asset_id","version","canvas","dimensions","offset","crop","has_alpha")
                             if field in r}})
    for name in INDEXES:
        p=REPO/name
        sources["Context/Knowledge/"+name]=(p,{"bytes":p.stat().st_size,"sha256":digest(p),"source_path":name})
    dest=root.parent/"P00_Delivery"/f"review_{task}_GPT.zip"
    dest.parent.mkdir(exist_ok=True)
    temp=dest.with_suffix(".zip.pending")
    inventory={}
    canonical={}
    order=lambda n: (n!="verification.json",n.startswith("Review/"),n)
    try:
        with ZipFile(temp,"w",compression=ZIP_DEFLATED,compresslevel=3,allowZip64=False) as archive:
            for name in SECTIONS:
                archive.mkdir(name)
            for name in sorted(sources,key=order):
                source,row=sources[name]
                h=row["sha256"]
                if h in canonical:
                    inventory[canonical[h]].setdefault("other_project_paths",[]).append(row["source_path"])
                    continue
                canonical[h]=name
                inventory[name]=row
                archive.write(source,name)
            archive.writestr("SHA256SUMS.txt","".join(f'{r["sha256"]}  {n}\n' for n,r in sorted(inventory.items())))
            archive.writestr("CONTENTS.json",json.dumps(inventory,ensure_ascii=False,indent=2))
        verify_gpt(temp,inventory)
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)
    print(dest)
    print(f"{len(inventory)} validated payload files, SHA-256 {digest(dest)}")

if __name__=="__main__":
    p=cli(__doc__)
    p.add_argument("mode",choices=["gpt","baseline"])
    p.add_argument("--task",help="Task such as T06_3 or T06.3")
    p.add_argument("--output",type=Path,help="Explicit archival baseline destination. GPT uses the canonical path.")
    p.add_argument("--include-list",type=Path,help="JSON array of required project-relative original files")
    a=p.parse_args()
    root,engine,m=configuration(a.config)
    task=(a.task or m["stage"]).replace(".","_")
    if not TASK.fullmatch(task): p.error("invalid task number")
    required=read(a.include_list) if a.include_list else []
    if not isinstance(required,list) or not all(isinstance(path,str) for path in required):
        p.error("--include-list must contain a JSON array of project-relative file paths")
    if a.mode=="gpt":
        if a.output:
            p.error("GPT delivery always uses the canonical P00_Delivery destination")
        export_gpt(root,engine,m,task,required)
    else:
        if a.output is None:
            p.error("An explicit archive path is required for an archival baseline export")
        run(root,engine,m,task,a.output,True,required)
