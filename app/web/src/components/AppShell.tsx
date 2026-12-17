import * as React from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { GitCommitHorizontal, ShieldCheck } from "lucide-react";
import { useHealth } from "@/lib/api";
import { NAV, navForPath } from "@/nav";
import { cn } from "@/lib/utils";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { useTopBarContent } from "./topbar";
import { HashChip } from "./HashChip";

function Wordmark() {
  return (
    <div className="flex items-center gap-3 px-2">
      <div className="relative flex h-9 w-9 items-center justify-center rounded-md bg-accent/10 ring-1 ring-accent/40">
        <ShieldCheck className="h-5 w-5 text-accent" aria-hidden />
      </div>
      <div className="flex flex-col leading-none">
        <span className="text-[17px] font-bold tracking-[0.12em] text-fg">AMASCA</span>
        <span className="mt-1 text-xs font-medium tracking-[0.04em] text-fg-subtle">Console</span>
      </div>
    </div>
  );
}

function Sidebar() {
  const listRef = React.useRef<HTMLUListElement>(null);

  // Arrow-key navigation between sidebar links (Tab still works as usual).
  const onKeyDown = (e: React.KeyboardEvent<HTMLUListElement>) => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    const links = Array.from(listRef.current?.querySelectorAll<HTMLAnchorElement>("a[data-nav]") ?? []);
    const idx = links.findIndex((l) => l === document.activeElement);
    if (idx < 0) return;
    e.preventDefault();
    const next =
      e.key === "Home" ? 0 : e.key === "End" ? links.length - 1 : (idx + (e.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
    links[next]?.focus();
  };

  return (
    <aside
      className="fixed inset-y-0 left-0 z-30 flex w-sidebar flex-col border-r border-border bg-surface/80 backdrop-blur"
      aria-label="Primary"
    >
      <div className="flex h-16 items-center border-b border-border px-4">
        <NavLink to="/" aria-label="AMASCA Console, overview" className="rounded-md">
          <Wordmark />
        </NavLink>
      </div>
      <nav className="flex-1 overflow-y-auto px-3 py-4">
        <div className="mb-2 px-3 eyebrow">Workspace</div>
        <ul ref={listRef} onKeyDown={onKeyDown} className="flex flex-col gap-1">
          {NAV.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end}
                data-nav
                title={item.hint}
                className={({ isActive }) =>
                  cn(
                    "group relative flex h-11 items-center gap-3 rounded-md px-3 text-[15px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                    isActive ? "bg-accent/10 text-fg" : "text-fg-muted hover:bg-surface-2 hover:text-fg",
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive ? (
                      <span aria-hidden className="absolute inset-y-2 left-0 w-[3px] rounded-r-full bg-accent" />
                    ) : null}
                    <item.icon
                      className={cn("h-5 w-5 shrink-0", isActive ? "text-accent" : "text-fg-subtle group-hover:text-fg-muted")}
                    />
                    <span>{item.label}</span>
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="border-t border-border px-5 py-4 text-xs leading-5 text-fg-subtle">
        Scan, rank, generate a check sequence, verify, learn.
        <br />
        Unknown is never shown as safe.
      </div>
    </aside>
  );
}

function RepoHead() {
  const health = useHealth({ retry: 1 });
  if (health.isPending) return <span className="h-7 w-40 animate-pulse rounded-md bg-surface-2" aria-label="Loading repository head" />;
  if (health.isError || !health.data)
    return (
      <SimpleTooltip content="The API did not answer /api/health.">
        <span
          tabIndex={0}
          className="inline-flex items-center gap-1.5 rounded-md border border-dashed border-unknown/60 px-2 py-1 text-xs font-medium text-unknown-fg"
        >
          <span className="h-1.5 w-1.5 rounded-full bg-unknown" aria-hidden />
          API unreachable
        </span>
      </SimpleTooltip>
    );
  const { ok, repo_head, version } = health.data;
  return (
    <div className="flex items-center gap-3">
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-fg-muted">
        <span className={cn("h-2 w-2 rounded-full", ok ? "bg-accent" : "bg-unknown")} aria-hidden />
        {ok ? "API online" : "API degraded"}
        {version ? <span className="font-mono text-fg-subtle">v{version}</span> : null}
      </span>
      <span className="inline-flex items-center gap-1.5">
        <GitCommitHorizontal className="h-4 w-4 text-fg-subtle" aria-hidden />
        <span className="sr-only">Repository head</span>
        <HashChip value={repo_head} head={7} tail={0} />
      </span>
    </div>
  );
}

function TopBar() {
  const { pathname } = useLocation();
  const item = navForPath(pathname);
  const { subtitle, actions } = useTopBarContent();
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-border bg-bg/85 px-8 backdrop-blur">
      <div className="flex min-w-0 items-center gap-3">
        {item ? <item.icon className="h-5 w-5 shrink-0 text-accent" aria-hidden /> : null}
        <span className="shrink-0 text-lg font-semibold text-fg">{item?.label ?? "AMASCA Console"}</span>
        {subtitle ? (
          <>
            <span className="text-fg-subtle" aria-hidden>
              /
            </span>
            <span className="min-w-0 truncate text-base text-fg-muted">{subtitle}</span>
          </>
        ) : null}
      </div>
      <div className="flex shrink-0 items-center gap-4">
        {actions}
        <RepoHead />
      </div>
    </header>
  );
}

/** Layout route: sidebar + top bar + scrollable content. */
export function AppShell() {
  return (
    <div className="min-h-screen bg-bg">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-accent focus:px-4 focus:py-2 focus:text-accent-fg"
      >
        Skip to content
      </a>
      <Sidebar />
      <div className="pl-sidebar">
        <TopBar />
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1600px] px-8 py-8 focus:outline-none">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
