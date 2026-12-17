/**
 * Lets a page put content into the shell's top bar (subtitle slot, actions).
 * PageHeader does this for you; use `useTopBar` directly only for custom layouts.
 *
 * The setter and the content live in separate contexts so that pages which set
 * content never re-render when the top bar content changes (no update loops).
 */
import * as React from "react";

export interface TopBarContent {
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
}

type Setter = (c: TopBarContent) => void;

const SetterContext = React.createContext<Setter | null>(null);
const ContentContext = React.createContext<TopBarContent>({});

export function TopBarProvider({ children }: { children: React.ReactNode }) {
  const [content, setContent] = React.useState<TopBarContent>({});
  return (
    <SetterContext.Provider value={setContent}>
      <ContentContext.Provider value={content}>{children}</ContentContext.Provider>
    </SetterContext.Provider>
  );
}

export function useTopBarContent(): TopBarContent {
  return React.useContext(ContentContext);
}

/** Set the top bar subtitle / actions while the calling component is mounted. */
export function useTopBar(content: TopBarContent, deps: React.DependencyList = []) {
  const setContent = React.useContext(SetterContext);
  React.useEffect(() => {
    if (!setContent) return;
    setContent(content);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setContent, ...deps]);
  React.useEffect(() => {
    if (!setContent) return;
    return () => setContent({});
  }, [setContent]);
}
