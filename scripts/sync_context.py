"""Update generated context and optionally publish only after a fast-forward check."""
import json
import re
import subprocess
from pathlib import Path

from common import REPO, cli, configuration, read, write
from scan_assets import REG, collect, generated
from verify_assets import compare

OUTPUTS = (
    "assets/ASSET_REGISTRY.json","assets/LAYER_COORDINATES.json",
    "assets/ASSET_DEPENDENCIES.json","reviews/REVIEW_INDEX.json",
    "context/PROJECT_TREE.txt","context/LOCAL_SNAPSHOT.json","context/SYNC_STATE.json",
)
PUBLIC_SUFFIXES={".md",".json",".txt",".py"}
FILENAME = re.compile(r"(?i)(?:^|/)(?:\.env[^/]*|config\.local\.json|[^/]*\.pending|__pycache__)(?:/|$)")
SENSITIVE = re.compile(r"(?i)gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{30,}|"
                       r"(?<![\w])[A-Z]:[\\/][^\s]+|"
                       r"(?:X-Amz-Signature|X-Goog-Signature|access_token|signature|sig)=[^\s&]{10,}|"
                       r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[a-z0-9_-]{25,}|"
                       r"[\w.+-]+@(?!users\.noreply\.github\.com)[\w.-]+\.[a-z]{2,}")
FIXTURE = "tests/rgba_probe.png"

def git(*args):
    r=subprocess.run(["git","-C",str(REPO),*args],check=True,stdout=subprocess.PIPE)
    return r.stdout

def audit_staged():
    files=git("diff","--cached","--name-only","--diff-filter=ACMR","-z").decode("utf8").split("\0")
    for name in filter(None,files):
        if FILENAME.search(name) or (Path(name).suffix not in PUBLIC_SUFFIXES and name not in {".gitignore",".gitattributes",FIXTURE}):
            raise ValueError("Ineligible public file: "+name)
        payload=git("show",":"+name)
        if name==FIXTURE:
            from PIL import Image
            from io import BytesIO
            import hashlib
            with Image.open(BytesIO(payload)) as im:
                assert im.size==(80,60) and im.mode=="RGBA"
                im.load()
            fixture=json.loads(git("show",":tests/rgba_probe.json"))
            assert hashlib.sha256(payload).hexdigest()==fixture["sha256"]
            continue
        if SENSITIVE.search(payload.decode("utf8")):
            raise ValueError("Possible private text in staged file: "+name)

def preflight():
    if git("status","--porcelain"):
        raise ValueError("Working tree must be clean for automatic publication")
    if git("branch","--show-current").strip()!=b"main":
        raise ValueError("Automatic publication is limited to main")
    git("fetch","origin","main")
    if git("merge-base","HEAD","origin/main").strip()!=git("rev-parse","HEAD").strip():
        if git("rev-parse","origin/main").strip()!=git("rev-parse","HEAD").strip():
            raise ValueError("Local and remote differ with unpublished local commits. Reconcile explicitly.")
    git("merge","--ff-only","origin/main")

def inputs_changed(rows, previous):
    current={r["path"]:r for r in rows}
    earlier={r["path"]:r for r in previous if r["present"]}
    return {"added":sorted(current.keys()-earlier.keys()),"removed":sorted(earlier.keys()-current.keys()),
            "modified":sorted(k for k in current.keys()&earlier.keys()
                              if current[k]["sha256"]!=earlier[k]["sha256"])}

def emit(root,engine,m):
    old=read(REG) if REG.exists() else {"files":[]}
    rows=collect(root,engine,m)
    snapshot=generated(rows,{r["path"]:r for r in old["files"]},m)
    check=compare(root,engine,m,snapshot,rows)
    if not check["ok"]:
        print(json.dumps(check,ensure_ascii=False))
        raise ValueError("Resolve inventory consistency errors before publishing")
    drift=[{"path":r["path"],"issue":"previous locked bytes changed or disappeared"}
           for r in old["files"] if r["present"] and r["status"] in {"frozen","source"}
           and (r["path"] not in rows or r["sha256"]!=rows[r["path"]]["sha256"])]
    if drift:
        print(json.dumps(drift,ensure_ascii=False))
        raise ValueError("Locked baseline changed. Reconcile explicit approval before updating snapshot.")
    coords={r["asset_id"]:{k:r[k] for k in ("path","dimensions","canvas","offset","crop","alpha_bbox","coordinate_space","coverage_4k") if k in r}
            for r in rows.values() if r["canvas"] and r.get("dimensions")}
    dep={r["asset_id"]:{k:r[k] for k in ("path","dependencies","stack","compatibility_for") if k in r}
         for r in rows.values() if r["dependencies"] or r["stack"] or "compatibility_for" in r}
    all_reviews=[{k:r[k] for k in ("path","sha256","file_bytes","updated_utc")} for r in rows.values()
                 if r["path"].startswith("05_Review/") and r["path"].count("/")==1]
    write(REG,snapshot)
    write(REPO/"assets/LAYER_COORDINATES.json",{"origin":"top-left; right/bottom excluded", "items":coords})
    dependencies = {"back_to_front": m["occlusion_back_to_front"], "items": dep}
    if m.get("fixed_occlusion"):
        dependencies["fixed_occlusion"] = m["fixed_occlusion"]
    write(REPO/"assets/ASSET_DEPENDENCIES.json", dependencies)
    review_index={"project_stage":m["stage"],"items":all_reviews}
    if m.get("gpt_delivery"):
        review_index["gpt_delivery"]=m["gpt_delivery"]
    write(REPO/"reviews/REVIEW_INDEX.json",review_index)
    dirs={}
    for path in rows:
        parts=path.split("/")
        for depth in range(1,min(4,len(parts)-1)+1):
            key="/".join(parts[:depth])
            dirs[key]=dirs.get(key,0)+1
    (REPO/"context").mkdir(exist_ok=True)
    (REPO/"context/PROJECT_TREE.txt").write_text(
        "Local project paths and external @engine mount. Counts include descendants.\n\n"+
        "\n".join(f'{"  "*(k.count("/"))}{k.rsplit("/",1)[-1]}/  ({dirs[k]})' for k in sorted(dirs))+"\n",
        encoding="utf8",newline="\n")
    change=inputs_changed(rows.values(),old["files"])
    metadata=REPO/"context/LOCAL_SNAPSHOT.json"
    value={k:snapshot[k] for k in ("project_stage","statuses","files_present","images_present")}
    value["verified"]=check["ok"]
    value["manifest_sha256"]=rows["manifest.json"]["sha256"]
    task=(REPO/"tasks/CURRENT_TASK.md").read_text(encoding="utf8").splitlines()[0]
    identified=re.search(r"\b(?:P\d{2}|T\d{2}(?:[._]\d+)?)\b",task)
    value["coordination_task"]=identified.group(0) if identified else None
    value["latest_review_indexes"]=[i["path"] for i in all_reviews
        if f"/{m['stage']}_" in i["path"] or f"/review_{m['stage']}." in i["path"]
        or f"/review_{m['stage']}_" in i["path"]]
    if metadata.exists() and not any(change.values()):
        change=read(metadata)["last_nonempty_diff"]
    value["last_nonempty_diff"]=change if metadata.exists() else {**change,"added":[],"initial_scan":True}
    write(metadata,value)
    print(json.dumps({k:v for k,v in value.items() if k!="last_nonempty_diff"},ensure_ascii=False))

def record():
    head=git("show","-s","--format=%H%n%cI","HEAD").decode().splitlines()
    write(REPO/"context/SYNC_STATE.json",{"snapshot_commit":head[0],"snapshot_commit_time":head[1],
         "notes":"Points to the context data commit. The following Git commit records this pointer."})

def commit(message):
    git("-c","user.name=Wallpaper Project","-c","user.email=wallpaper-project@users.noreply.github.com",
        "commit","-m",message)

if __name__=="__main__":
    p=cli(__doc__)
    group=p.add_mutually_exclusive_group()
    group.add_argument("--publish",action="store_true",help="Fetch/fast-forward, scan, audit, commit, and push main")
    group.add_argument("--audit-staged",action="store_true",help="Check the exact staged bytes, including the fixture")
    group.add_argument("--record",action="store_true",help="Record the current data commit in SYNC_STATE.json")
    a=p.parse_args()
    if a.audit_staged:
        audit_staged()
    elif a.record:
        record()
    else:
        if a.publish: preflight()
        emit(*configuration(a.config))
        if a.publish:
            git("add","--",*(x for x in OUTPUTS if (REPO/x).exists()))
            audit_staged()
            if git("diff","--cached","--name-only").strip():
                commit("Refresh verified local project context")
                record()
                git("add","--","context/SYNC_STATE.json")
                audit_staged()
                commit("Record the published project snapshot")
                git("push","origin","refs/heads/main:refs/heads/main")
