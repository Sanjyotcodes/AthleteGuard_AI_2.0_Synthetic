import { useMemo, useState } from "react";
import { Database, FileCheck2, Info, Upload } from "lucide-react";
import { Panel, Stat } from "../components/ui";
import { human, num, pct } from "../lib/format";
import type { Dataset } from "../types";

const TABLE_HELP: Record<string, string> = {
  "players.csv": "One row per player: who they are and their team.",
  "wellness.csv": "One row per player per day they answered the morning questionnaire.",
  "training_sessions.csv": "One row per training session or match session: minutes and effort (RPE 0–10).",
  "fixtures.csv": "One row per team per match.",
  "appearances.csv": "One row per player per match: minutes played and role.",
  "injuries.csv": "One row per injury: start date and return date (blank if still out).",
  "illnesses.csv": "Optional. One row per illness episode.",
};

export function DatasetView({ data }: { data: Dataset }) {
  const [tab, setTab] = useState("overview");
  const [dictFilter, setDictFilter] = useState("");
  const tabs: [string, string][] = [
    ["overview", "Data & quality"],
    ["byod", "Use your own data"],
    ["dictionary", "Data dictionary"],
    ["protocol", "How models are trained & tested"],
  ];
  const c = data.counts;
  const dict = useMemo(
    () => (data.dictionary_rows || []).filter((r) => !dictFilter || [r.field, r.table, r.provenance, r.method].some((v) => String(v).toLowerCase().includes(dictFilter.toLowerCase()))),
    [data.dictionary_rows, dictFilter],
  );
  const proto = (data.protocol_json || {}) as Record<string, unknown>;
  return (
    <>
      <div className="stats four">
        <Stat label="Players" value={num(c.athletes, 0)} note={`In ${c.teams ?? data.teams.length} teams${data.source_type === "synthetic" ? " (all fictional)" : ""}`} />
        <Stat label="Player-days" value={Number(c.player_days ?? 0).toLocaleString()} note={`Every player monitored every day, ${data.min_date} to ${data.max_date}`} />
        <Stat label="Wellness reports" value={Number(c.wellness_reports).toLocaleString()} note={`Morning questionnaires answered (${pct(Number(c.wellness_reports) / Math.max(1, Number(c.player_days)), 0)} of player-days)`} />
        <Stat label="Training sessions" value={Number(c.training_sessions).toLocaleString()} note={`Plus ${Number(c.fixtures ?? 0).toLocaleString()} team fixtures and ${Number(c.injury_events ?? 0).toLocaleString()} injury episodes`} />
      </div>
      <div className="tabs" role="group" aria-label="Dataset views">
        {tabs.map(([k, l]) => (
          <button key={k} aria-pressed={tab === k} className={tab === k ? "active" : ""} onClick={() => setTab(k)}>
            {l}
          </button>
        ))}
      </div>
      {tab === "overview" && (
        <>
          <div className="two-col">
            <Panel title={data.label || "Dataset"} sub={data.source_type === "synthetic" ? "Demonstration dataset · every record is simulated" : "Club dataset"}>
              <p>{data.attribution}</p>
              <dl className="facts">
                <div>
                  <dt>Season</dt>
                  <dd>
                    {data.season_label} · {data.min_date} to {data.max_date}
                  </dd>
                </div>
                <div>
                  <dt>Warm-up period</dt>
                  <dd>Until {data.warmup_until}: histories are still filling, so most players cannot be scored yet</dd>
                </div>
                <div>
                  <dt>Teams</dt>
                  <dd>
                    {data.teams.length}
                    {data.source_type === "synthetic" ? " · team and player names are invented" : ""}
                  </dd>
                </div>
                <div>
                  <dt>Data fingerprint (SHA-256)</dt>
                  <dd className="mono wrap">{data.sha256}</dd>
                </div>
              </dl>
            </Panel>
            <Panel title="Questionnaire completeness" sub="Share of answered questionnaires that include each question">
              <div className="missing-list">
                {Object.entries(data.audit.missing_fraction).map(([k, v]) => (
                  <div key={k}>
                    <span>{human(k)}</span>
                    <div className="bar-track" aria-hidden="true">
                      <i style={{ width: `${(1 - v) * 100}%` }} />
                    </div>
                    <b className="tabular">{pct(1 - v, 1)}</b>
                  </div>
                ))}
              </div>
              <p className="caption">This is completeness within answered questionnaires. Days with no questionnaire at all are shown in each player's history.</p>
            </Panel>
          </div>
          {data.quality && (
            <Panel title="Is the simulated data realistic?" sub="Automatic checks run every time the dataset is generated">
              <div className="stats three">
                <Stat label="Consistency checks passed" value={`${data.quality.integrity_pass} / ${data.quality.integrity_total}`} note="E.g. no minutes while injured, one fixture per team per day, no future data in features" />
                <Stat label="Realism checks within tolerance" value={`${data.quality.fidelity_within_tolerance} / ${data.quality.fidelity_total}`} note="Compared with the real reference data the simulator learned from" />
                <Stat label="Known differences" value={data.quality.flagged.length} note="Listed below; each is explained in the project report" />
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Statistic outside tolerance</th>
                      <th>Real reference</th>
                      <th>Simulated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.quality.flagged.map((f) => (
                      <tr key={f.stat}>
                        <td>
                          {f.domain === "SM" ? "Wellness" : "Matches"} · {human(f.stat)}
                        </td>
                        <td className="tabular">{num(f.real, 3)}</td>
                        <td className="tabular">{num(f.synthetic, 3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          )}
          <Panel title="Teams and their role in testing" sub="Development teams train the models; held-out teams are only used to test them">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Team</th>
                    <th>Role</th>
                    <th>Players</th>
                    <th>Player-days</th>
                    <th>Readiness reports</th>
                  </tr>
                </thead>
                <tbody>
                  {data.audit.cohorts.map((r, i) => (
                    <tr key={i}>
                      <td>{String(r.team_name ?? r.team_id)}</td>
                      <td>{String(r.cohort ?? r.season)}</td>
                      <td className="tabular">{r.athletes}</td>
                      <td className="tabular">{Number(r.rows).toLocaleString()}</td>
                      <td className="tabular">{Number(r.readiness_observations).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="caption">{data.audit.membership}</p>
          </Panel>
          {!!data.sources?.length && (
            <div className="two-col">
              <Panel title="What the simulator learned from" sub="Real public datasets used only for overall patterns; no real person is copied">
                <ul className="evidence-list">
                  {data.sources.map((s) => (
                    <li key={s.id}>
                      <Database size={18} aria-hidden="true" />
                      <div>
                        <strong>
                          {s.name} · {s.status}
                        </strong>
                        <p>
                          {s.license ? `Licence: ${s.license}. ` : "No licence: not used. "}
                          {s.domain_shift || s.reason || s.citation || ""}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </Panel>
              <Panel title="Simulation assumptions" sub="Links the real data cannot confirm; each one is configurable and tested">
                <ul className="plain-list">
                  {(data.assumptions || []).map((a) => (
                    <li key={a.id}>
                      <b>{a.id}</b> {a.link}
                    </li>
                  ))}
                </ul>
              </Panel>
            </div>
          )}
        </>
      )}
      {tab === "byod" && (
        <>
          <div className="notice">
            <Upload size={21} aria-hidden="true" />
            <div>
              <strong>This website runs on any dataset in the same format</strong>
              <p>
                Replace the demonstration data with a club's own records and every page works unchanged. The models are retrained and re-tested on
                the club's data; nothing trained on fictional players is used for real athletes.
              </p>
            </div>
          </div>
          <Panel title="Four steps from club files to this dashboard" sub="Run locally by the project team; no data leaves the machine">
            <ol className="steps-list">
              <li>
                <strong>Export the club's records as CSV files</strong> in the format below (one folder), plus a short protocol file listing which teams
                and dates are used for training and which for testing.
              </li>
              <li>
                <strong>Check and convert:</strong> <code>python -m synth.ingest --source club_folder --out data/datasets/club_2026</code>. The check
                stops with a clear message if a column is missing, a date is malformed, a score is out of range, or a player is unknown.
              </li>
              <li>
                <strong>Build features and train:</strong> <code>python -m synth.features --run data/datasets/club_2026</code> then{" "}
                <code>python -m synth.train_bundle --run data/datasets/club_2026</code>. The models are locked before they are tested.
              </li>
              <li>
                <strong>Open the dashboard on that data:</strong> set <code>ATHLETEGUARD_DATASET=data/datasets/club_2026</code> and start the app.
              </li>
            </ol>
            <p className="caption">
              Minimum sensible size: at least one full season and roughly 20 or more regularly reporting players. Real injury records are needed before
              the injury score can be trusted. Treat the first season as a validation period, not for decisions.
            </p>
          </Panel>
          <Panel title="Required files and columns" sub="Bold = required · dates as YYYY-MM-DD · scales as in the questionnaire">
            <div className="contract-grid">
              {Object.entries(data.data_contract || {}).map(([file, spec]) => (
                <div key={file} className="contract-card">
                  <h3>
                    <FileCheck2 size={16} aria-hidden="true" /> {file}
                    {spec.file_optional ? <span className="chip small">optional</span> : null}
                  </h3>
                  <p className="caption">{TABLE_HELP[file]}</p>
                  <p>
                    {spec.required.map((c) => (
                      <code key={c} className="req">
                        {c}
                      </code>
                    ))}
                    {spec.optional.map((c) => (
                      <code key={c}>{c}</code>
                    ))}
                  </p>
                </div>
              ))}
            </div>
            <p className="caption">
              Questionnaire scales: readiness 1–10 (10 = most ready); fatigue, sleep quality, soreness, stress, mood 1–5 (5 = best); sleep in hours.
              Session effort RPE 0–10. Blank cells are treated as missing, never as zero.
            </p>
          </Panel>
        </>
      )}
      {tab === "dictionary" && (
        <Panel title="Every field, where it comes from and how it is used" sub="Source tags: SM = SoccerMon-informed · CA = Caribou/Transfermarkt-informed · DERIVED = computed · ASSUMPTION = simulation rule · IDENTITY = fictional">
          <div className="table-controls">
            <input aria-label="Filter dictionary" placeholder="Filter fields…" value={dictFilter} onChange={(e) => setDictFilter(e.target.value)} />
          </div>
          <div className="table-wrap tall">
            <table>
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Table</th>
                  <th>Source</th>
                  <th>Used as</th>
                  <th>How it is made</th>
                  <th>Limits</th>
                </tr>
              </thead>
              <tbody>
                {dict.map((r) => (
                  <tr key={r.field}>
                    <td className="mono">{r.field}</td>
                    <td>{r.table}</td>
                    <td>
                      <span className={`prov prov-${String(r.provenance).toLowerCase()}`}>{r.provenance}</span>
                    </td>
                    <td>{human(r.model_role)}</td>
                    <td>{r.method}</td>
                    <td>{r.limitations}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
      {tab === "protocol" && (
        <Panel title="How the models are trained and tested" sub="Fixed before any test result is looked at">
          <ul className="evidence-list">
            <li>
              <Info size={18} aria-hidden="true" />
              <div>
                <strong>Readiness dip (3 days)</strong>
                <p>
                  Each morning, using only earlier reports: will readiness fall at least one standard deviation below the player's own 28-day average on
                  any of the next three days? Unknown when the player does not report all three days.
                </p>
              </div>
            </li>
            <li>
              <Info size={18} aria-hidden="true" />
              <div>
                <strong>New injury (7 days)</strong>
                <p>Will a new injury start in the next seven days? Not scored while the player is already injured or ill.</p>
              </div>
            </li>
            <li>
              <Info size={18} aria-hidden="true" />
              <div>
                <strong>Training and testing split</strong>
                <p>
                  Development teams ({(proto.development_teams as string[] | undefined)?.length ?? "—"}) up to {String(proto.policy ? (proto.policy as string[])[1] : "—")} train
                  and tune the models, with separate blocks for model choice (to {String(proto.fit_end)}), probability calibration, uncertainty sets and
                  the Alert policy. Then the models are locked and tested on the same teams from {String(proto.temporal_holdout_from)} and on{" "}
                  {(proto.external_teams as string[] | undefined)?.length ?? "—"} teams never used in development.
                </p>
              </div>
            </li>
          </ul>
          <details className="data-table">
            <summary>Full protocol file</summary>
            <pre className="document">{JSON.stringify(proto, null, 2)}</pre>
          </details>
        </Panel>
      )}
    </>
  );
}
