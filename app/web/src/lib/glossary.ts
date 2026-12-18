/**
 * Definitions of the console's terms, in one place. Used by <Term> (hover / focus tooltip) and the Help page.
 * Neutral wording: finding, check sequence, actor, reference trigger, faulty / patched, variant, violation.
 */
export interface GlossaryEntry {
  term: string;
  definition: string;
}

export const GLOSSARY = {
  CONFIRMED: {
    term: "Confirmed",
    definition:
      "The independent oracle found a property violation and two fresh replays reproduced it with matching digests. Recorded as CONFIRMED / PROPERTY_VIOLATION_REPLAYED.",
  },
  UNCONFIRMED: {
    term: "No violation established",
    definition:
      "No violation was established within the budget (or the evidence was incomplete or contradictory). It is not a claim that the code is safe. Recorded as UNCONFIRMED.",
  },
  VERIFIED_NEGATIVE_SCOPE: {
    term: "Verified negative (scoped)",
    definition:
      "A reviewed negative for one stated property and scope only. It says nothing about other properties or the contract as a whole. Recorded as VERIFIED_NEGATIVE_SCOPE.",
  },
  no_verdict: {
    term: "Not tested (unknown)",
    definition:
      "Not tested, not testable, timed out or failed. No verdict is recorded, so the outcome is unknown; it is never counted as negative or safe.",
  },
  pr_auc: {
    term: "PR-AUC",
    definition:
      "Area under the precision-recall curve of a ranking model on a held-out pool: how well it puts confirmed-positive findings near the top. It ranks findings; it does not verify them.",
  },
  family_ci: {
    term: "Family bootstrap CI",
    definition:
      "95% confidence interval (CI) from resampling contract families, not single contracts. Near-duplicate contracts therefore do not narrow the interval artificially.",
  },
  check_sequence: {
    term: "Check sequence",
    definition:
      "The ordered calls (actor, function, value) the agent proposes to test one finding against a stated property on an isolated copy of the contract.",
  },
  reference_trigger: {
    term: "Reference trigger",
    definition:
      "A hand-written check sequence for a reference case. It shows that the verifier reports the violation on the faulty fixture and not on the patched one.",
  },
  faulty_patched: {
    term: "Faulty / patched fixture",
    definition:
      "Two versions of the same reference contract: the faulty one contains the defect, the patched one fixes it. Both are run with the same check sequence.",
  },
  variant: {
    term: "Variant",
    definition:
      "A transformed copy of a faulty / patched pair (behaviour kept, code changed), used to test whether detection and verification still hold.",
  },
  replay_digest: {
    term: "Replay digest",
    definition:
      "A hash of the state transitions recorded when a check sequence is replayed on a fresh chain. Two fresh replays with the same digest show the result is reproducible.",
  },
  registry_record: {
    term: "Registry record",
    definition:
      "An entry in the local provenance registry that commits the evidence manifest hash of an attempt. Later changes to the evidence can then be detected.",
  },
  label_snapshot: {
    term: "Label snapshot",
    definition:
      "A frozen, versioned set of labels built from verifier outcomes (POSITIVE, NEGATIVE_SCOPE, UNLABELED) used for retraining. UNLABELED is unknown, not negative.",
  },
  finding: {
    term: "Finding",
    definition: "A location reported by a scanner as suspicious. A warning, not a result: it becomes a result only after verification.",
  },
  actor: {
    term: "Actor",
    definition:
      "The account the verifier sends each step of a check sequence from. Its privilege and funding come from the recipe and are recorded in the evidence manifest.",
  },
  oracle: {
    term: "Independent oracle",
    definition:
      "The check that decides whether a replay violated the stated property. It is separate from the agent that proposed the check sequence.",
  },
  evidence_manifest: {
    term: "Evidence manifest",
    definition:
      "The file the verifier writes for one attempt, listing its evidence files with their hashes. Its own hash is what a registry record commits.",
  },
  top_k: {
    term: "Top-k",
    definition:
      "How many of the highest-ranked findings a run selects for testing. Findings below that cut are not tested in the run: their outcome is unknown.",
  },
  model_score: {
    term: "Model score",
    definition: "The ranking model's prediction used to order findings for testing. It is not a verdict and not a probability of a defect.",
  },
} satisfies Record<string, GlossaryEntry>;

export type GlossaryKey = keyof typeof GLOSSARY;
