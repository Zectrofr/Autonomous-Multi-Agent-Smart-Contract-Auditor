import * as React from "react";

/**
 * True while the page is being printed (beforeprint / afterprint, or a `print` media match).
 * While printing, every <details> inside `rootSelector` is opened, and restored afterwards, so collapsed
 * evidence (feedback, raw files) appears on paper.
 */
export function usePrintMode(rootSelector = ".run-print-root"): boolean {
  const [printing, setPrinting] = React.useState<boolean>(
    () => typeof window !== "undefined" && !!window.matchMedia?.("print").matches,
  );
  React.useEffect(() => {
    const opened: HTMLDetailsElement[] = [];
    const on = () => {
      document.querySelectorAll<HTMLDetailsElement>(`${rootSelector} details:not([open])`).forEach((d) => {
        d.open = true;
        opened.push(d);
      });
      setPrinting(true);
    };
    const off = () => {
      while (opened.length) {
        const d = opened.pop();
        if (d) d.open = false;
      }
      setPrinting(false);
    };
    const mq = window.matchMedia?.("print");
    const onMq = (e: MediaQueryListEvent) => (e.matches ? on() : off());
    window.addEventListener("beforeprint", on);
    window.addEventListener("afterprint", off);
    mq?.addEventListener?.("change", onMq);
    if (mq?.matches) on();
    return () => {
      window.removeEventListener("beforeprint", on);
      window.removeEventListener("afterprint", off);
      mq?.removeEventListener?.("change", onMq);
    };
  }, [rootSelector]);
  return printing;
}
