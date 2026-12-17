/**
 * Offline Shiki setup: fine-grained imports of three grammars and one theme,
 * JavaScript regex engine (no WASM). Loaded lazily the first time code is shown.
 */
import type { HighlighterCore, ThemedToken } from "shiki/core";

export type CodeLang = "solidity" | "json" | "diff" | "text";
export const CODE_THEME = "github-dark-default";

let promise: Promise<HighlighterCore> | null = null;

export function getHighlighter(): Promise<HighlighterCore> {
  if (!promise) {
    promise = (async () => {
      const [{ createHighlighterCore }, { createJavaScriptRegexEngine }, sol, json, diff, theme] = await Promise.all([
        import("shiki/core"),
        import("shiki/engine/javascript"),
        import("shiki/langs/solidity.mjs"),
        import("shiki/langs/json.mjs"),
        import("shiki/langs/diff.mjs"),
        import("shiki/themes/github-dark-default.mjs"),
      ]);
      return createHighlighterCore({
        themes: [theme.default],
        langs: [sol.default, json.default, diff.default],
        engine: createJavaScriptRegexEngine(),
      });
    })();
    promise.catch(() => {
      promise = null;
    });
  }
  return promise;
}

export async function tokenize(code: string, lang: CodeLang): Promise<ThemedToken[][] | null> {
  if (lang === "text") return null;
  const hl = await getHighlighter();
  return hl.codeToTokensBase(code, { lang, theme: CODE_THEME });
}
