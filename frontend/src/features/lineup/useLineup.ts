import { useEffect, useMemo, useReducer, useState } from "react";
import { initialState, lineupReducer } from "./reducer";
import { browserStore, draftKey, loadDraft, saveDraft } from "./storage";
import type { DraftScope, LoadResult } from "./storage";
import type { LineupAction, LineupState } from "./types";

// The scope key and the draft live in ONE reducer state so they change atomically: a team/date switch can
// never save the previous scope's draft under the new scope's key.
type Scoped = { key: string | null; s: LineupState };
type ScopedAction = { type: "scopedLoad"; key: string; result: LoadResult; roster: string[] } | LineupAction;

function scopedReducer(state: Scoped, action: ScopedAction): Scoped {
  if (action.type === "scopedLoad")
    return { key: action.key, s: lineupReducer(initialState(), { type: "load", draft: action.result.draft, roster: action.roster }) };
  return { ...state, s: lineupReducer(state.s, action) };
}

export function useLineup(scope: DraftScope | null, roster: string[] | null) {
  const store = useMemo(() => browserStore(), []);
  const [state, dispatch] = useReducer(scopedReducer, { key: null, s: initialState() });
  const [load, setLoad] = useState<LoadResult | null>(null);
  const key = scope ? draftKey(scope) : null;
  const rosterSig = roster ? roster.join(",") : null;
  useEffect(() => {
    if (!scope || !roster || !key) return;
    const result = loadDraft(store, scope, roster);
    setLoad(result);
    dispatch({ type: "scopedLoad", key, result, roster });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, rosterSig, store]);
  const ready = key != null && state.key === key;
  const [saved, setSaved] = useState<boolean | null>(null);
  useEffect(() => {
    if (!ready || !scope) return;
    setSaved(saveDraft(store, scope, state.s.draft));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.s.draft, ready]);
  return {
    ready,
    state: state.s,
    dispatch: dispatch as (a: LineupAction) => void,
    persistent: store != null && saved !== false,
    load,
  };
}
