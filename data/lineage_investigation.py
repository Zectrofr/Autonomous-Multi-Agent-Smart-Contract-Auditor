"""Audit literal SolidiFI snippet reversal; keep derivation and split grouping separate."""
import argparse
import difflib
import json
from pathlib import Path
import re

from auditor.finding_records import canonical, checked, digest
from data.family_manifest import normalized, components, verify, validate_assignments


def reverse_snippets(raw, snippets):
    """Remove only exact official snippet+newline forms, recording sequential byte edits.

    Longest snippet first, reference tie-break; leading-newline form before
    trailing-newline form. No identifiers, pragmas, statements or comments are
    rewritten. The result is not declared an original until full bytes match.
    """
    current, edits = normalized(raw), []
    for ref, snippet in sorted(snippets.items(), key=lambda x: (-len(normalized(x[1]).strip()), x[0])):
        body = normalized(snippet).strip()
        if not body:
            raise ValueError("Empty snippet")
        for mode, needle in (("leading_newline",b"\n"+body),("trailing_newline",body+b"\n")):
            while True:
                offset = current.find(needle)
                if offset < 0:
                    break
                edits.append({"offset_in_current_bytes":offset,"removed_hex":needle.hex(),
                              "snippet_ref":ref,"mode":mode,"removed_sha256":digest(needle)})
                current = current[:offset]+current[offset+len(needle):]
    return current,edits


def replay_edits(raw, edits):
    current=normalized(raw)
    for edit in edits:
        offset=edit["offset_in_current_bytes"];removed=bytes.fromhex(edit["removed_hex"])
        if offset<0 or current[offset:offset+len(removed)]!=removed or digest(removed)!=edit["removed_sha256"]:
            raise ValueError("Reconstruction edit does not match input bytes")
        current=current[:offset]+current[offset+len(removed):]
    return current


def investigate(root, previous, snippets_dir, run_id):
    root,previous,snippets_dir=Path(root).resolve(),Path(previous).resolve(),Path(snippets_dir).resolve()
    target=root/"artifacts"/run_id/"data"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}",run_id) or not target.resolve().is_relative_to(root) or target.parent.exists():
        raise ValueError("A fresh repository artifact run is required")
    verify(previous,previous/"excluded-assignments.json")
    old_bytes=(previous/"families.json").read_bytes();old=json.loads(old_bytes)
    files={name:checked(previous,name,sha) for name,sha in old["files_sha256"].items()}
    files["previous-families.json"]=old_bytes
    prov=json.loads(files["provenance.json"])
    extras_raw=(snippets_dir/"provenance.json").read_bytes();extras=json.loads(extras_raw)
    files["snippet-provenance.json"]=extras_raw
    snippets={}
    revision=old["repositories"]["tool"][1]
    for row in extras["files"]:
        if not row["upstream_path"].startswith("bugs/Re-entrancy/tf/"):
            continue
        url=f"https://raw.githubusercontent.com/DependableSystemsLab/SolidiFI/{revision}/{row['upstream_path']}"
        if row["revision"]!=revision or row["url"]!=url or not re.fullmatch(r"bugs/Re-entrancy/tf/[0-9]+\.txt",row["upstream_path"]):
            raise ValueError("Unexpected snippet revision or URL")
        ref="snippets/"+row["file"]
        if ref in snippets: raise ValueError("Duplicate snippet")
        snippets[ref]=checked(snippets_dir,row["file"],row["sha256"])
    files.update(snippets)
    originals={r["upstream_path"]:("evidence/"+r["file"],files["evidence/"+r["file"]]) for r in prov["files"]
               if r["repository"]=="tool" and r["upstream_path"].endswith(".sol")}
    results=[];records=[]
    for record in old["records"]:
        raw=files[record["source_ref"]]
        if (root/record["path"]).read_bytes()!=raw:
            raise ValueError("Current corpus differs from inspected source")
        ann=json.loads(files[record["annotation_ref"]])
        removed=set(ann["bug_lines"])
        failed=b"".join(line for i,line in enumerate(normalized(raw).splitlines(keepends=True),1) if i not in removed)
        corrected,edits=reverse_snippets(raw,snippets)
        if replay_edits(raw,edits)!=corrected: raise ValueError("Edit replay mismatch")
        matches=[{"path":name,"reference":ref,"raw_sha256":digest(b),"normalized_sha256":digest(normalized(b))}
                 for name,(ref,b) in sorted(originals.items()) if normalized(b)==corrected]
        prior_matches=[name for name,(_,b) in sorted(originals.items()) if normalized(b)==failed]
        count_matches=len(edits)==len(ann["injections"])
        # Exact content equality alone is not enough to claim complete logged reversal.
        status="exact_normalized_content" if matches and count_matches and record["injection_spans_match"] else "unresolved"
        stem=Path(record["path"]).stem
        failed_ref=f"reconstruction/{stem}.lines.sol";fixed_ref=f"reconstruction/{stem}.literal.sol"
        files[failed_ref]=failed;files[fixed_ref]=corrected
        comparisons=[]
        for name,(ref,b) in sorted(originals.items()):
            # No fuzzy score becomes an identity. Full newline-normalized equality only.
            comparisons.append({"path":name,"reference":ref,"exact_normalized_equal":normalized(b)==corrected})
        diff_ref=f"reconstruction/{stem}.diff"
        files[diff_ref]="".join(difflib.unified_diff(failed.decode().splitlines(True),corrected.decode().splitlines(True),
                                                fromfile="logged-line-deletion",tofile="literal-snippet-reversal")).encode()
        row={"source_id":record["source_id"],"path":record["path"],"benchmark_match":record["upstream_match"],
             "derivation_status":status,"original_candidates":matches,"ambiguous_original_paths":len(matches)>1,
             "prior_line_deletion_matches":prior_matches,"failed_reconstruction_ref":failed_ref,"corrected_reconstruction_ref":fixed_ref,
             "difference_ref":diff_ref,"edits":edits,"logged_injections":len(ann["injections"]),"literal_removals":len(edits),
             "removal_count_matches_log":count_matches,"comparisons":comparisons,
             "remaining_uncertainty":"Historical generating revision and project/clone relationships are not established; identical original paths remain ambiguous"}
        results.append(row)
        updated=dict(record,derivation_status=status,split_policy="keep_uncertainty_group_together",
                     uncertainty_group="current-25-corpus-relationship-review-pending",
                     grouping_reason="Whole cohort kept together until cross-original clone/project relationships are reviewed; this is a split block, not a claim of one project",
                     grouping_evidence=["investigation.json"],lineage_status="unresolved",project_lineage=None,
                     reason="Documented original content derivation; project grouping uses conservative whole-cohort uncertainty block")
        updated["original_matches"]=[{"path":m["path"],"revision":revision,"sha256":m["raw_sha256"],
                                      "evidence":[m["reference"],fixed_ref,"investigation.json"],"method":"exact_normalized_after_audited_literal_snippet_reversal"} for m in matches] if status!="unresolved" else []
        records.append(updated)
    report={"format_version":1,"method":"literal-snippet-reversal-v1","source_count":len(results),
            "exact_normalized_original_count":sum(r["derivation_status"]=="exact_normalized_content" for r in results),
            "unresolved_derivation_count":sum(r["derivation_status"]=="unresolved" for r in results),
            "ambiguous_original_path_count":sum(r["ambiguous_original_paths"] for r in results),
            "prior_exact_match_count":sum(bool(r["prior_line_deletion_matches"]) for r in results),
            "benchmark_normalized_match_count":sum(r["benchmark_match"]=="normalized_newlines" for r in results),
            "injection_log_match_count":sum(r["removal_count_matches_log"] for r in results),
            "unresolved_project_lineage_count":len(results),"conservative_component_count":1,
            "snippet_count":len(snippets),
            "records":results,"upstream_tool_revision":revision,
            "limitations":["Matching normalized content is not a historical execution attestation or proof of unrelated originals.",
                           "No final split or security labels generated; entire cohort is one conservative split block."]}
    files["investigation.json"]=canonical(report)
    groups=components(records,old["links"])
    for r in records:r["component_id"]=groups[r["source_id"]]
    manifest=dict(old,records=records,component_count=len(set(groups.values())),
                  grouping_policy_version="whole-cohort-uncertainty-v1",split_status="no_split_created",
                  split_eligible_source_count=len(records),files_sha256={n:digest(b) for n,b in files.items()})
    assignments=[{"source_id":r["source_id"],"split":"excluded"} for r in records]
    validate_assignments(manifest,assignments)
    target.mkdir(parents=True,exist_ok=False)
    for name,b in files.items():
        p=target/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    (target/"families.json").write_bytes(canonical(manifest))
    (target/"excluded-assignments.json").write_bytes(canonical(assignments))
    verify(target,target/"excluded-assignments.json")
    return target,report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous",type=Path,required=True)
    parser.add_argument("--snippets",type=Path,required=True)
    parser.add_argument("--run-id",required=True)
    args=parser.parse_args()
    try:
        path,report=investigate(Path(__file__).resolve().parents[1],args.previous,args.snippets,args.run_id)
        print(json.dumps({"artifact_path":str(path),**{k:v for k,v in report.items() if k.endswith("count")}},indent=2))
    except (OSError,ValueError,KeyError,TypeError) as exc:parser.exit(1,f"error: investigation failed: {exc}\n")


if __name__=="__main__":main()
