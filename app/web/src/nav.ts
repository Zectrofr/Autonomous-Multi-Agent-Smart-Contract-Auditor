import { Activity, Boxes, BrainCircuit, CircleHelp, Database, LayoutDashboard, ScanSearch, ShieldCheck } from "lucide-react";
import type { ComponentType } from "react";

export interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  /** One line describing the page (used for the sidebar tooltip and aria). */
  hint: string;
  /** Match child routes too (e.g. /runs/:runId). */
  end?: boolean;
}

/** Single source of truth for sidebar order and page titles. Add new pages here. */
export const NAV: NavItem[] = [
  { to: "/", label: "Overview", icon: LayoutDashboard, hint: "Pipeline status at a glance", end: true },
  { to: "/audit", label: "Audit", icon: ScanSearch, hint: "Run the pipeline on a contract" },
  { to: "/dataset", label: "Dataset", icon: Database, hint: "Corpus, scan funnel and provenance" },
  { to: "/models", label: "Models", icon: BrainCircuit, hint: "Ranking models and comparison" },
  { to: "/verification", label: "Verification", icon: ShieldCheck, hint: "Cases, labels and validation" },
  { to: "/runs", label: "Runs", icon: Activity, hint: "Recorded pipeline runs and evidence" },
  { to: "/help", label: "Help", icon: CircleHelp, hint: "What the console shows and does not claim" },
];

export const BRAND_ICON = Boxes;

export function navForPath(pathname: string): NavItem | undefined {
  if (pathname === "/") return NAV[0];
  return NAV.filter((n) => n.to !== "/").find((n) => pathname === n.to || pathname.startsWith(`${n.to}/`));
}
