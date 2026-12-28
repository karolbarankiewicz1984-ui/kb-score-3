"""Owner-only, exact five-case source review; never opens a settlement ledger.

Inventory is possible without a private key. With a matching local key, only
native home/away names for the pinned cases leave the verified source chain.
No sport API, no result selection, no settlement or worktree mutation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from src.kb3_pitch_uefa_evidence import restore
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

PIN = "b19fcb2c50d2407de0a6fdcf8461bfb8659d33306b4ec1526dd12d47737fb5b0"
EXPECTED_IDS = {"m_1ronn6", "m_264TKg", "m_4dpQ5H", "m_4fc4dD", "m_26fCsN"}
FILES = {"RECEIPT.json", "SOURCE.enc", "SOURCE.manifest.json"}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def canon(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def sha(v):
    return hashlib.sha256(canon(v)).hexdigest()


def utc(s):
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    need(d.utcoffset() == timedelta(0), "UTC_REQUIRED")
    return d


def load_plan(path):
    p = json.loads(path.read_bytes())
    need(p["schema"] == "KB3_SHIFTED_KICKOFF_OWNER_READONLY_PLAN_V1"
         and p["plan_sha256"] == PIN == sha({k:v for k,v in p.items() if k != "plan_sha256"}),
         "OWNER_PLAN_PIN")
    need(len(p["cases"]) == len(EXPECTED_IDS)
         and {c["native_match_id"] for c in p["cases"]} == EXPECTED_IDS,
         "OWNER_PLAN_CASES")
    return p


def inventory(plan, root):
    manifests, receipts = {}, {}
    for key, source in plan["sources"].items():
        d = root / source["folder"]
        need(set(source["files"]) == FILES, "BUNDLE_FILE_SCOPE")
        data = {}
        for name, pin in source["files"].items():
            raw = (d / name).read_bytes()
            oid = hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
            need(len(raw) == pin["size"] and oid == pin["git_blob"], "BUNDLE_GIT_PIN")
            data[name] = raw
        receipt = json.loads(data["RECEIPT.json"])
        manifest = json.loads(data["SOURCE.manifest.json"])
        need(sha({k:v for k,v in receipt.items() if k != "report_sha256"})
             == receipt["report_sha256"] == source["report_sha256"], "BUNDLE_RECEIPT_PIN")
        need(receipt["source_chain_sha256"] == source["source_chain_sha256"]
             == manifest["proof"]["final_chain_sha256"]
             and receipt["run_utc"] == source["run_utc"], "BUNDLE_CHAIN_OR_CLOCK_PIN")
        cipher = data["SOURCE.enc"]
        need(len(cipher) == manifest["ciphertext_bytes"] and hashlib.sha256(cipher).hexdigest()
             == receipt["source_cipher_sha256"] == manifest["ciphertext_sha256"], "BUNDLE_CIPHER_PIN")
        manifests[key], receipts[key] = manifest, receipt
    decisions = receipts[plan["revised"]]["settlement_decisions"]
    for case in plan["cases"]:
        matches = [d for d in decisions if d["forecast_id"] == case["forecast_id"]]
        need(len(matches)==1, "OWNER_SETTLE_DECISION_UNIQUE")
        d=matches[0]; a,b=utc(case["original_frozen_kickoff_utc"]),utc(case["provider_revised_kickoff_utc"])
        need(d["league"] == case["league"] and d["native_match_id"] == case["native_match_id"]
             and d["reason"] == "KICKOFF_CHANGED_REVIEW_REQUIRED"
             and d["provider_reported_kickoff_utc"] == case["provider_revised_kickoff_utc"]
             and d["original_kickoff_utc"] == case["original_frozen_kickoff_utc"]
             and d["original_forecast_capture_utc"] == case["frozen_capture_utc"]
             and d["manual_review_required"] is True and d["automatic_settlement_permitted"] is False
             and d["provider_home_id_matches_original"] is True and d["provider_away_id_matches_original"] is True
             and d["original_capture_before_earliest_90m_cutoff"] is True
             and a != b and abs((b-a).total_seconds()/60 - d["kickoff_delta_minutes"]) < .001
             and utc(case["frozen_capture_utc"]) <= utc(case["host_publication_utc"]) <= min(a,b)-timedelta(minutes=90),
             "OWNER_CASE_RECEIPT_OR_CLOCK_DRIFT")
        need(receipts[case["frozen_bundle"]]["run_utc"] == case["frozen_capture_utc"], "FROZEN_RUN_CLOCK")
    need(len({x["recipient_fingerprint_sha256"] for x in manifests.values()}) == 1,
         "MULTIPLE_RECIPIENTS_REVIEW_REQUIRED")
    return manifests


def source_team_names(receipts, case, expected_kickoff, *, frozen):
    resource=f"pitchapi:m0720:fixtures:{case['league']}:2026/2027"
    selected=[r for r in receipts if r["resource"] == resource]
    need(len(selected)==1,"FIXTURE_RESOURCE_NOT_UNIQUE")
    source=selected[0]
    if frozen:
        need(source["chain_sha256"] == case["frozen_source_chain_sha256"]
             and utc(source["completed_at_utc"]) <= utc(case["frozen_capture_utc"]),"FROZEN_RESOURCE_CHAIN_OR_CLOCK")
    found=[m for m in source["payload"]["matches"] if m["id"] == case["native_match_id"]]
    need(len(found)==1,"FIXTURE_ID_NOT_UNIQUE")
    match=found[0]
    need(utc(match["time_utc"]) == utc(expected_kickoff),"FIXTURE_SOURCE_CLOCK")
    teams={}
    for side in ("home","away"):
        team=match.get(side+"_team")
        need(isinstance(team,dict) and team.get("id") == case[f"frozen_{side}_team_id"],"FIXTURE_SIDE_ID")
        name=team.get("name")
        need(isinstance(name,str) and bool(name.strip()),"FIXTURE_SIDE_NAME")
        teams[side]=name.strip()
    return teams


def key_fingerprint(path):
    key=serialization.load_pem_private_key(path.read_bytes(),password=None)
    need(isinstance(key,rsa.RSAPrivateKey),"OWNER_KEY_NOT_RSA")
    return hashlib.sha256(key.public_key().public_bytes(serialization.Encoding.DER,
                          serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()


def find_local_key(directory, fingerprint):
    # Only candidate key files inside the owner's explicit KB3 private directory.
    directory=directory.resolve(strict=True)
    candidates=[]
    for p in directory.rglob('*'):
        if p.suffix.lower() not in ('.pem','.key','.priv') or p.is_symlink() or not p.is_file():
            continue
        if not p.resolve().is_relative_to(directory) or p.stat().st_size>64*1024:
            continue
        candidates.append(p)
        need(len(candidates)<=256,"OWNER_KEY_SEARCH_SCOPE_TOO_LARGE")
    matches=[]
    for p in sorted(candidates):
        try:
            if key_fingerprint(p)==fingerprint:
                matches.append(p)
        except (ValueError,TypeError,OSError):
            pass
    need(bool(matches),"OWNER_MATCHING_KEY_NOT_FOUND_USE_EXPLICIT_PATH")
    # Multiple copies with the exact same public fingerprint represent the same key.
    return matches[0]


def review(plan, root, key):
    bundles={}
    for name, source in plan["sources"].items():
        d=root/source["folder"]
        bundle=restore(d/"SOURCE.enc", d/"SOURCE.manifest.json",key,include_receipts=True)
        need(bundle["validated"] is True and bundle["proof"]["final_chain_sha256"]
             == source["source_chain_sha256"],"OWNER_RESTORED_CHAIN")
        bundles[name]=bundle["receipts"]
    result=[]
    for case in plan["cases"]:
        a=source_team_names(bundles[case["frozen_bundle"]],case,case["original_frozen_kickoff_utc"],frozen=True)
        b=source_team_names(bundles[plan["revised"]],case,case["provider_revised_kickoff_utc"],frozen=False)
        need(a==b,"FIXTURE_TEAM_NAMES_CHANGED_REVIEW_REQUIRED")
        result.append({"league":case["league"],"native_match_id":case["native_match_id"],
                       "provider_teams_by_side":a,"original_and_revised_identity_verified":True,
                       "revised_kickoff_utc":case["provider_revised_kickoff_utc"],
                       "official_result_verified":False,"automatic_settlement_permitted":False})
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--archive-root',type=Path,required=True)
    keys=parser.add_mutually_exclusive_group()
    keys.add_argument('--owner-key',type=Path)
    keys.add_argument('--key-directory',type=Path)
    args=parser.parse_args()
    p=load_plan(args.plan); manifests=inventory(p,args.archive_root)
    print('SHIFTED_OWNER_INVENTORY_PASS',len(manifests),'BUNDLES',len(p['cases']),'CASES',flush=True)
    if not (args.owner_key or args.key_directory):
        print('SHIFTED_OWNER_SOURCE_MAPPING_PENDING_LOCAL_KEY NO_SETTLEMENT NO_RESULT_LABEL_SELECTED')
        return
    fingerprint=next(iter(manifests.values()))['recipient_fingerprint_sha256']
    key=args.owner_key or find_local_key(args.key_directory,fingerprint)
    need(key_fingerprint(key)==fingerprint,'OWNER_KEY_FINGERPRINT_MISMATCH')
    rows=review(p,args.archive_root,key)
    for row in rows:
        print('SHIFTED_OWNER_CASE',json.dumps(row,ensure_ascii=False,sort_keys=True))
    print('SHIFTED_OWNER_NATIVE_MAPPING_PASS',len(rows),'NO_SETTLEMENT NO_RESULT_LABEL_SELECTED')


if __name__=='__main__':
    main()
