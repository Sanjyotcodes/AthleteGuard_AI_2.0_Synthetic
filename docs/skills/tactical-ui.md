# Project-authored skill: tactical UI and data-preserving redesign (AthleteGuard)

Not an official/third-party skill. Read with PLAN_AND_SKILL.md and docs/ui/UI_DECISIONS.md.

1. **Evidence is never reduced.** Before UI work, update `docs/ui/DATA_DISPLAY_INVENTORY.md`; afterwards prove
   parity with `scripts/ui_api_snapshot.py compare` and `scripts/ui_protect_hashes.py verify`. Do not wrap existing
   evidence in collapsed containers, downsample charts, merge fields or drop precision.
2. **Frontend computes no science.** Status, thresholds, probabilities, conformal sets and SHAP come from the API.
   Plain-language text restates returned values only (`components/analysis/interpret.ts`). Null renders "—".
3. **Tactics = staff draft.** Never auto-fill, rank or exclude by risk; roles are staff-entered; status is context.
   All lineup changes go through `features/lineup/reducer.ts` (pure, tested by `npm run test:unit`).
   Storage holds IDs only, scoped by team|cutoff|mode, validated against the scoped roster.
4. **Identity is presentation.** `adapters/players.ts` aliases/jerseys never replace or alter source IDs; no
   generated faces/traits; overrides only from consented owner data with provenance.
5. **3D is optional.** 2D must work with WebGL absent; 3D stays lazy, on-demand, DPR ≤1.5, local assets only,
   with DOM labels and a synchronized list. Respect reduced motion with real no-motion branches.
6. **Verify in a browser.** `npm run build`, `npm run test:unit`, `npx playwright test core tactics` (server running),
   screenshots via `SHOT_DIR=… npx playwright test screens`. Record what actually ran in BUILD_STATUS.md.
