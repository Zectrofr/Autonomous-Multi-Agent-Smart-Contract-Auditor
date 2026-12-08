"""X1 historical fork replay (guide p.22), preparation stage.

This package is the X1.1 groundwork: an eligibility shortlist (`incidents.json`),
a per-incident recipe schema that reuses the P1 trusted oracle, and a run harness
skeleton that forks pinned chain state inside the existing container isolation.

Hard separations the guide requires, enforced here:
  - X1 results are NEVER merged into the frozen headline results. Every run writes
    under artifacts/<run_id>/x1/ and the records carry `stratum: "x1"`.
  - The reference PoC stays evaluator-only: it is a reference trigger, never shown
    to the agent, exactly like the case reference triggers.
  - Generated code never receives RPC credentials. The fork URL is read from the
    environment by the trusted harness and reaches the node only through the
    restricted read-only RPC proxy.

Without an archive RPC endpoint the harness refuses cleanly (X1.2/X1.3 cannot run).
What the repo owner must provide is listed in docs/member1/x1-prep-handoff.md.
"""
