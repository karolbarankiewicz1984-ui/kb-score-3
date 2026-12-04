"""Pack existing owner reports into one local file. No network, encryption or publishing."""
import argparse
import json
import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MAX = 20 * 1024 * 1024

def private_path(p):
    p = Path(p).expanduser().resolve()
    if p.is_relative_to(ROOT):
        raise ValueError("OWNER_FILES_MUST_BE_OUTSIDE_REPO")
    return p

def read(p, schema):
    path = private_path(p)
    with path.open("rb") as stream:
        raw = stream.read(MAX + 1)
    if len(raw) > MAX:
        raise ValueError("INPUT_TOO_LARGE")
    obj = json.loads(raw)
    if not isinstance(obj, dict) or obj.get("schema") != schema:
        raise ValueError("UNEXPECTED_INPUT_SCHEMA")
    return obj

def pack(report, destination, audit=None, teams=None):
    out = private_path(destination)
    if out in [private_path(p) for p in (report,audit,teams) if p is not None]:
        raise ValueError("OUTPUT_COLLISION")
    data = {"schema":"kb3-owner-bundle-v1",
            "report":read(report,"kb3-owner-forecast-report-v1"),
            "audit":read(audit,"kb3-readonly-holdout-weekly-research-v1") if audit else None,
            "team_map":read(teams,"kb3-owner-team-map-v1") if teams else None}
    raw = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
    if len(raw)>MAX:
        raise ValueError("BUNDLE_TOO_LARGE")
    out.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,tmp = tempfile.mkstemp(prefix=".kb3-bundle-",dir=out.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp,out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",required=True,type=Path)
    parser.add_argument("--audit",type=Path)
    parser.add_argument("--teams",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    pack(args.report,args.out,args.audit,args.teams)
    print("Private local bundle created. Not encrypted; transfer only via an authorized private channel.")

if __name__=="__main__":
    main()
