"""Check local bytes, authoritative coordinates, Alpha and recorded dependencies."""
from pathlib import Path

from common import cli, configuration, from_ref, read, write
from scan_assets import REG, collect

def compare(root,engine,m,registry,current=None):
    rows=current if current is not None else collect(root,engine,m)
    expected={i["path"]:i for i in registry["files"] if i["present"]}
    errors=[]
    for name in sorted(expected.keys()-rows.keys()):
        errors.append({"path":name,"issue":"deleted after snapshot"})
    for name in sorted(rows.keys()-expected.keys()):
        errors.append({"path":name,"issue":"added after snapshot"})
    for name,row in rows.items():
        was=expected.get(name,{})
        for field in ("sha256","dimensions","has_alpha","alpha_bbox","alpha_extrema","offset","canvas","crop","dependencies","status"):
            if was and row.get(field)!=was.get(field):
                errors.append({"path":name,"issue":"snapshot drift: "+field})
        if row.get("expected_sha256") and row["sha256"]!=row["expected_sha256"]:
            errors.append({"path":name,"issue":"authoritative hash mismatch"})
        if "expected_dimensions" in row and row.get("dimensions")!=row["expected_dimensions"]:
            errors.append({"path":name,"issue":"authoritative size mismatch"})
        if row.get("image_read_error"):
            errors.append({"path":name,"issue":"image read failure"})
        if row.get("category") in {"Eyes","Hair","Clothing","Accessories","Bottle"} and row.get("expected_dimensions")==[5120,2884] and not row.get("has_alpha"):
            errors.append({"path":name,"issue":"expected alpha channel"})
        if row["crop"] and row["canvas"]:
            x,y,X,Y=row["crop"]
            w,h=row["canvas"]
            if not (0<=x<X<=w and 0<=y<Y<=h and [X-x,Y-y]==row["dimensions"]):
                errors.append({"path":name,"issue":"coordinate or canvas mismatch"})
        for dep in row["dependencies"]+row["reviews"]+row["previews"]:
            if not from_ref(root,engine,dep).is_file():
                errors.append({"path":name,"issue":"unavailable evidence or dependency","reference":dep})
    return {"ok":not errors,"files_verified":len(rows),"issue_count":len(errors),"issues":errors}

if __name__=="__main__":
    p=cli(__doc__)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root,engine,m=configuration(a.config)
    result=compare(root,engine,m,read(REG))
    write(a.output,result)
    print(f'{result["files_verified"]} checked, {result["issue_count"]} issues')
    raise SystemExit(0 if result["ok"] else 1)
