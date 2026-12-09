# Working together

This workflow supersedes the earlier requirement to obtain a verbal or written
sign-off before independent work or local compatibility checks. Either team member
can run it from the repository root:

```text
python -B docs/member2/workflow.py
```

Member 2 maintains source provenance, benchmark annotations, offline evaluation,
and the fixture schemas. Member 1 can work in parallel on independent evidence
validation and integrity checks in its owned directories. Both team members can
read the same versioned fixtures and run the same test command in their own
checkout. Local edits become visible to the other team member when it has access
to the same files or receives the same repository revision.

Use the existing four-record proposal as a pinned fixture format. Make compatible
local changes, run the checks, and repair failures in the owning component.
For a breaking format change, introduce a separate version and fixtures so the
previous version continues to work. Actual producer/consumer compatibility
requires a test using output from the producer and the real reader. Until that
exists, the recorded result covers fixtures only. No human sign-off substitutes
for a missing test.

The command writes a content-addressed corpus inventory after tests pass.
Each record preserves source path, actual byte hash, newline-normalized duplicate
key, annotation hash, origin when available, and annotation status. Missing or
malformed annotations stay visible. Duplicate keys identify matching content;
family lineage and train/test splits require further data. Unresolved security
findings stay unlabeled. The inventory is reproducible project data and contains
no execution results.
