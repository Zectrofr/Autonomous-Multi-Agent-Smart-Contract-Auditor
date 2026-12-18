import * as React from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Compass, GitCommitHorizontal, Search, Presentation, RotateCw, ShieldCheck, TriangleAlert } from "lucide-react";
import { usePreflight, useHealth, type ServiceCheck } from "@/lib/api";
import { NAV, navForPath } from "@/nav";
import { cn } from "@/lib/utils";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { useTopBarContent } from "./topbar";
import { HashChip } from "./HashChip";
import { CommandPalette } from "./CommandPalette";
import { Tour } from "./Tour";

function Wordmark() {
  return (
    <div className="flex items-center gap-3 px-2">
      <div className="relative flex h-9 w-9 items-center justify-center rounded-md bg-accent/10 ring-1 ring-accent/40">
        <ShieldCheck className="h-5 w-5 text-accent" aria-hidden />
      </div>
      <div className="hidden flex-col leading-none min-[1200px]:flex">
        <span className="text-[length:calc(17px+var(--fs-bump))] font-bold tracking-[0.12em] text-fg">AMASCA</span>{" "}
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
      className="fixed inset-y-0 left-0 z-30 flex w-[72px] flex-col min-[1200px]:w-sidebar border-r border-border bg-surface/80 backdrop-blur"
      aria-label="Primary"
    >
      <div className="flex h-16 items-center border-b border-border px-3 min-[1200px]:px-4">
        <NavLink to="/" aria-label="AMASCA Console overview" className="rounded-md">
          <Wordmark />
        </NavLink>
      </div>
      <nav className="flex-1 overflow-y-auto px-3 py-4">
        <div className="mb-2 hidden px-3 eyebrow min-[1200px]:block">Workspace</div>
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
                    "group relative flex h-11 items-center gap-3 rounded-md px-3 text-[length:calc(15px+var(--fs-bump))] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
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
                    <span className="sr-only min-[1200px]:not-sr-only">{item.label}</span>
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="help-text hidden border-t border-border px-5 py-4 text-xs leading-5 text-fg-subtle min-[1200px]:block">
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

/** One service chip: accent dot = available, amber dashed = not available, neutral = not checked (unknown). */
function ServiceChip({
  name,
  suffix,
  check,
  pending,
}: {
  name: string;
  suffix?: string;
  check: ServiceCheck | undefined;
  pending: boolean;
}) {
  const ok = check?.ok;
  const state = pending && !check ? "checking" : ok === true ? "available" : ok === false ? "not available" : "not checked";
  return (
    <SimpleTooltip content={<span className="block max-w-[320px]">{name}{suffix ? ` (${suffix})` : ""}: {state}. {check?.detail ?? ""}</span>}>
      <span
        data-service={name}
        data-state={state}
        className={cn(
          "inline-flex h-7 items-center gap-1.5 whitespace-nowrap rounded-md border px-2 text-xs font-medium",
          ok === true && "border-border-strong text-fg-muted",
          ok === false && "border-dashed border-unknown/70 bg-unknown/5 text-unknown-fg",
          (ok === null || ok === undefined) && "border-border text-fg-subtle",
        )}
      >
        <span
          className={cn(
            "h-1.5 w-1.5 rounded-full",
            ok === true ? "bg-accent" : ok === false ? "bg-unknown" : "border border-fg-subtle bg-transparent",
          )}
          aria-hidden
        />
        {name}
        {suffix ? <span className="hidden font-mono text-fg-subtle 2xl:inline">{suffix}</span> : null}
        <span className="sr-only">: {state}</span>
      </span>
    </SimpleTooltip>
  );
}

/** Header service status from GET /api/preflight (same checks as starting a run); refreshes every 30 s and on click. */
function ServiceStatus() {
  const pf = usePreflight();
  const o = pf.data?.ollama;
  return (
    <button
      type="button"
      onClick={() => void pf.refetch()}
      title={pf.data ? `Checked ${new Date(pf.data.checked_at).toLocaleTimeString()}; click to check again` : "Click to check again"}
      className="group flex items-center gap-1.5 rounded-md p-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
    >
      <span className="sr-only">Service status (click to check again):</span>
      <ServiceChip name="Ollama" suffix={o?.model} check={o} pending={pf.isFetching} />
      <ServiceChip name="Docker" check={pf.data?.docker} pending={pf.isFetching} />
      <ServiceChip name="foundry" check={pf.data?.foundry} pending={pf.isFetching} />
      {pf.isFetching ? <span className="sr-only">checking services</span> : null}
    </button>
  );
}

const PRESENTATION_KEY = "amasca.console.presentation";

function readPresentation(): boolean {
  try {
    return window.localStorage.getItem(PRESENTATION_KEY) === "1";
  } catch {
    return false;
  }
}

/** Presentation mode: +2px on every type size and secondary help text hidden; stored in localStorage. */
function usePresentation(): [boolean, (on: boolean) => void] {
  const [on, setOn] = React.useState<boolean>(readPresentation);
  React.useEffect(() => {
    document.documentElement.classList.toggle("presentation", on);
  }, [on]);
  const set = React.useCallback((v: boolean) => {
    setOn(v);
    try {
      window.localStorage.setItem(PRESENTATION_KEY, v ? "1" : "0");
    } catch {
      /* storage unavailable (private mode, policy): the mode still applies for this page view */
    }
  }, []);
  return [on, set];
}

const PresentationContext = React.createContext<[boolean, (on: boolean) => void]>([false, () => {}]);

function PresentationToggle() {
  const [on, set] = React.useContext(PresentationContext);
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={() => set(!on)}
      title="Presentation mode: larger text, secondary help hidden, all figures kept"
      className={cn(
        "inline-flex h-9 items-center gap-2 rounded-md border px-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        on ? "border-accent/50 bg-accent/10 text-accent" : "border-border-strong text-fg-muted hover:bg-surface-2 hover:text-fg",
      )}
    >
      <Presentation className="h-4 w-4" aria-hidden />
      Presentation
    </button>
  );
}

function PaletteButton({ onOpen }: { onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label="Open the command palette (Ctrl+K)"
      title="Command palette (Ctrl+K)"
      className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border-strong px-2.5 text-xs font-medium text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
    >
      <Search className="h-4 w-4" aria-hidden />
      <span className="hidden font-mono 2xl:inline">Ctrl K</span>
    </button>
  );
}

/** Global notice when /api/health does not answer: every figure on the page depends on the API. */
function ApiOfflineBanner() {
  const health = useHealth({ retry: 1, refetchInterval: (q) => (q.state.status === "error" ? 10_000 : 60_000) });
  if (!health.isError) return null;
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 border-b border-dashed border-unknown/60 bg-unknown/5 px-6 py-2 text-sm text-unknown-fg min-[1200px]:px-8">
      <TriangleAlert className="h-4 w-4 shrink-0" aria-hidden />
      <span>The console API is not answering. Figures cannot be loaded; nothing shown is a result. Checking again every 10 s.</span>
      <button
        type="button"
        onClick={() => void health.refetch()}
        className="inline-flex items-center gap-1 rounded-md border border-unknown/60 px-2 py-0.5 text-xs font-semibold hover:bg-unknown/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <RotateCw className={cn("h-3.5 w-3.5", health.isFetching && "animate-spin motion-reduce:animate-none")} aria-hidden />
        Retry now
      </button>
    </div>
  );
}

function TourButton({ onStart }: { onStart: () => void }) {
  return (
    <button
      type="button"
      onClick={onStart}
      title="Guided tour of the presenter path (arrow keys move, Esc exits)"
      className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border-strong px-2.5 text-sm font-medium text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
    >
      <Compass className="h-4 w-4" aria-hidden />
      Tour
    </button>
  );
}

function TopBar({ onPalette, onTour }: { onPalette: () => void; onTour: () => void }) {
  const { pathname } = useLocation();
  const item = navForPath(pathname);
  const { subtitle, actions } = useTopBarContent();
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-border bg-bg/85 px-6 backdrop-blur min-[1200px]:px-8">
      <div className="flex min-w-0 items-center gap-3">
        {item ? <item.icon className="h-5 w-5 shrink-0 text-accent" aria-hidden /> : null}
        <span className="shrink-0 text-lg font-semibold text-fg">{item?.label ?? "AMASCA Console"}</span>
        {subtitle ? (
          // only where there is room for it (the page header repeats the context below)
          <span className="hidden min-w-0 items-center gap-3 2xl:flex">
            <span className="text-fg-subtle" aria-hidden>
              /
            </span>
            <span className="min-w-0 truncate text-base text-fg-muted">{subtitle}</span>
          </span>
        ) : null}
      </div>
      <div className="flex shrink-0 items-center gap-4">
        {actions}
        <TourButton onStart={onTour} />
        <PaletteButton onOpen={onPalette} />
        <ServiceStatus />
        <PresentationToggle />
        <RepoHead />
      </div>
    </header>
  );
}

/** Layout route: sidebar + top bar + scrollable content. */
export function AppShell() {
  const presentation = usePresentation();
  const [paletteOpen, setPaletteOpen] = React.useState(false);
  const [tourOpen, setTourOpen] = React.useState(false);
  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return (
    <PresentationContext.Provider value={presentation}>
    <div className="min-h-screen bg-bg">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-accent focus:px-4 focus:py-2 focus:text-accent-fg"
      >
        Skip to content
      </a>
      <Sidebar />
      <div className="pl-[72px] min-[1200px]:pl-sidebar">
        <TopBar onPalette={() => setPaletteOpen(true)} onTour={() => setTourOpen(true)} />
        <ApiOfflineBanner />
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1600px] px-6 py-8 focus:outline-none min-[1200px]:px-8">
          <Outlet />
        </main>
      </div>
      <Tour open={tourOpen} onClose={() => setTourOpen(false)} />
      <CommandPalette
        open={paletteOpen}
        onOpenChange={setPaletteOpen}
        presentation={presentation[0]}
        onTogglePresentation={() => presentation[1](!presentation[0])}
      />
    </div>
    </PresentationContext.Provider>
  );
}
