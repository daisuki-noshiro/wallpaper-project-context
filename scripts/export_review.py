"""Export exact original file bytes to a local ZIP for daily or baseline review."""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from common import REPO, cli, configuration, digest, from_ref, read, write
from scan_assets import TASK, REG

INDEXES = ("assets/ASSET_REGISTRY.json","assets/LAYER_COORDINATES.json",
           "assets/ASSET_DEPENDENCIES.json","reviews/REVIEW_INDEX.json",
           "context/CURRENT_STATE.md","context/LAYER_RELATIONS.md","context/SYNC_STATE.json")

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
        import hashlib
        for entry,info in inventory.items():
            with check.open(entry) as member:
                if hashlib.file_digest(member,"sha256").hexdigest()!=info["sha256"]:
                    raise ValueError("Archive member hash mismatch: "+entry)
            assert check.getinfo(entry).file_size==info["bytes"]
        assert check.testzip() is None
    temp.replace(out)
    write(out.with_suffix(".contents.json"),{"package":out.name,"bytes":out.stat().st_size,"sha256":digest(out),
                                            "file_count":len(inventory),"files":inventory})

if __name__=="__main__":
    p=cli(__doc__)
    p.add_argument("mode",choices=["daily","baseline"])
    p.add_argument("--task",help="Task such as T06_3 or T06.3")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--include-list",type=Path,help="JSON array of required project-relative original files")
    a=p.parse_args()
    root,engine,m=configuration(a.config)
    task=(a.task or m["stage"]).replace(".","_")
    if not TASK.fullmatch(task): p.error("invalid task number")
    required=read(a.include_list) if a.include_list else []
    if not isinstance(required,list) or not all(isinstance(path,str) for path in required):
        p.error("--include-list must contain a JSON array of project-relative file paths")
    run(root,engine,m,task,a.output,a.mode=="baseline",required)
