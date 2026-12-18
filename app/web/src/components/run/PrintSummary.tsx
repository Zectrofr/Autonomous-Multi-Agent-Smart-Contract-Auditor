import type * as React from "react";
import { describeVerdict } from "@/components";
import { useRegistry, useRunAttempts, type RunRow } from "@/lib/api";

/**
 * Print-only evidence tables (hidden on screen): every finding with its verdict, execution status and reason code,
 * every attempt with oracle, manifest hash and both replay digests, and every registry record with its hashes.
 * On screen the same values sit in collapsible rows and tooltips.
 */
export function PrintSummary({ runId, rows }: { runId: string; rows: RunRow[] }) {
  const attemptsQ = useRunAttempts(runId);
  const regQ = useRegistry(runId);
  const attempts = attemptsQ.data?.attempts ?? [];
  const records = regQ.data?.records ?? [];
  return (
    <section className="hidden flex-col gap-6 text-[11px] leading-4 text-fg print:flex" aria-hidden>
      <h2 className="text-lg font-semibold">Evidence summary (all values as recorded)</h2>
      <PTable
        title="Findings and outcomes"
        head={["#", "Finding", "Outcome", "Execution status", "Reason code", "Attempt", "Test status"]}
        rows={rows.map((r) => [
          r.rank ?? "not recorded",
          r.finding_id,
          describeVerdict({
            verdict: r.outcome?.verdict,
            execution_status: r.outcome?.execution_status,
            reason_code: r.outcome?.reason_code,
            testStatus: r.test_status,
          }).label + (r.outcome?.verdict ? ` (recorded as ${r.outcome.verdict})` : " (no verdict recorded)"),
          r.outcome?.execution_status ?? "not recorded",
          r.outcome?.reason_code ?? "not recorded",
          r.outcome?.attempt_id ?? "not recorded",
          r.test_status ?? "not recorded",
        ])}
        empty="No rows in report.json."
      />
      <PTable
        title="Attempts"
        head={["Attempt", "Verdict / reason code", "Property / oracle id", "Manifest sha256", "Replay digests", "Digests match"]}
        rows={attempts.map((a) => [
          a.attempt_id ?? "not recorded",
          `${describeVerdict({ verdict: a.verdict, execution_status: a.execution_status, reason_code: a.reason_code }).label} (recorded as ${a.verdict ?? "no verdict"} / ${a.reason_code ?? "not recorded"} / ${a.execution_status ?? "status not recorded"})`,
          `${a.property_id ?? "not recorded"} / ${a.oracle_id ?? "not recorded"}`,
          a.manifest_sha256 ?? "not recorded",
          a.replays?.observation_digests?.length
            ? a.replays.observation_digests.map((d, i) => `${i + 1}: ${d}`).join("\n")
            : "not recorded",
          a.replays?.digests_match === true ? "yes" : a.replays?.digests_match === false ? "no" : "not recorded",
        ])}
        empty={attemptsQ.isError ? "Attempts could not be loaded (unknown)." : "No attempts recorded for this run."}
      />
      <PTable
        title="Registry records"
        head={["Record", "Finding", "Block", "Report hash", "Manifest sha256", "Transaction", "Record / bundle / revoked"]}
        rows={records.map((r) => [
          String(r.record_id),
          typeof r.finding_id === "string" ? r.finding_id : "not recorded",
          r.block ?? "not recorded",
          r.report_hash ?? "not recorded",
          r.manifest_sha256 ?? "not recorded",
          r.tx ?? "not recorded",
          [r.ok, r.bundle_valid, r.revoked].map((v) => (v === true ? "yes" : v === false ? "no" : "not recorded")).join(" / "),
        ])}
        empty={regQ.isError ? "Registry records could not be loaded (unknown)." : "No registry records for this run."}
      />
    </section>
  );
}

function PTable({ title, head, rows, empty }: { title: string; head: string[]; rows: React.ReactNode[][]; empty: string }) {
  return (
    <div className="flex flex-col gap-1">
      <h3 className="text-sm font-semibold">{title}</h3>
      {rows.length ? (
        <table className="w-full border-collapse">
          <thead>
            <tr>
              {head.map((h) => (
                <th key={h} className="border border-border bg-surface-2 px-1.5 py-1 text-left font-semibold">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                {r.map((c, j) => (
                  <td key={j} className="whitespace-pre-wrap break-all border border-border px-1.5 py-1 align-top font-mono">
                    {c}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="italic">{empty}</p>
      )}
    </div>
  );
}
