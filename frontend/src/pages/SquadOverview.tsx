import React, { useMemo, useState } from "react";
import { Activity, Bell, ClipboardCheck, Download, Eye, HeartPulse, Search, Shield, UserX } from "lucide-react";
import { Badge, Empty, Panel, Stat } from "../components/ui";
import { ReadinessChart } from "../components/charts";
import { PlayerAvatar, PlayerName } from "../components/player/PlayerAvatar";
import { identityFor, matchesQuery } from "../adapters/players";
import { availabilityNames, human, injuryHelp, injuryNames, num, pct, short, statusHelp, statusNames } from "../lib/format";
import type { InjuryStatus } from "../lib/format";
import type { Dataset, InjuryScore, Prediction, Squad } from "../types";

/** Column header with a one-line plain-language explanation underneath. */
function Th({ title, help }: { title: string; help: string }) {
  return (
    <th>
      {title}
      <small className="th-help">{help}</small>
    </th>
  );
}

export function InjuryChip({ s }: { s?: InjuryScore }) {
  if (!s) return <span className="muted">—</span>;
  return (
    <span className={`injury-chip ${s.status.toLowerCase()}`} title={injuryHelp[s.status as InjuryStatus]}>
      {injuryNames[s.status as InjuryStatus]}
    </span>
  );
}

export function AvailabilityChip({ value }: { value?: string }) {
  if (!value) return null;
  return <span className={`avail-chip ${value}`}>{availabilityNames[value] || human(value)}</span>;
}

export function Roster({ rows, onSelect, teamName }: { rows: Prediction[]; onSelect: (id: string) => void; teamName?: string }) {
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("all");
  const [sort, setSort] = useState("priority");
  const list = useMemo(() => {
    const filtered = rows.filter(
      (r) =>
        matchesQuery(r.athlete_id, search) &&
        (filter === "all" || r.status === filter || r.injury?.status === filter || r.availability === filter),
    );
    if (sort === "readiness") filtered.sort((a, b) => (a.readiness_latest ?? -1) - (b.readiness_latest ?? -1));
    if (sort === "injury") filtered.sort((a, b) => (b.injury?.probability ?? -1) - (a.injury?.probability ?? -1));
    if (sort === "number") filtered.sort((a, b) => (a.shirt_number ?? 999) - (b.shirt_number ?? 999));
    return filtered;
  }, [rows, search, filter, sort]);
  const download = () => {
    const text = [
      "athlete_id,player_name,position,as_of,availability,readiness_status,readiness_decline_probability,injury_status,injury_onset_probability,reporting_adherence",
      ...list.map((r) =>
        [r.athlete_id, r.player_name ?? "", r.position ?? "", r.as_of, r.availability ?? "", r.status, r.probability ?? "", r.injury?.status ?? "",
          r.injury?.probability ?? "", r.quality.wellness_adherence_7d ?? ""].join(","),
      ),
    ].join("\n");
    const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "athleteguard-squad.csv";
    a.click();
    URL.revokeObjectURL(url);
  };
  return (
    <Panel
      title={teamName ? `${teamName} roster` : "Squad roster"}
      sub={`${list.length} of ${rows.length} players · click a name for the full profile`}
      action={
        <button className="button ghost small" onClick={download}>
          <Download size={15} aria-hidden="true" />
          Export CSV
        </button>
      }
    >
      <div className="table-controls">
        <label className="search">
          <Search size={16} aria-hidden="true" />
          <input aria-label="Search player name, number or ID" placeholder="Search name, #number or ID" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        <select aria-label="Filter roster status" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="all">All players</option>
          {Object.entries(statusNames).map(([v, l]) => (
            <option key={v} value={v}>
              Readiness: {l}
            </option>
          ))}
          <option value="ELEVATED">Injury score: Elevated</option>
          <option value="injured">Currently injured</option>
          <option value="ill">Currently ill</option>
        </select>
        <select aria-label="Sort roster" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="priority">Review priority</option>
          <option value="injury">Injury score: high first</option>
          <option value="readiness">Readiness: low first</option>
          <option value="number">Shirt number</option>
        </select>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <Th title="Player" help="Name, number, team" />
              <Th title="Available?" help="Status recorded yesterday" />
              <Th title="Readiness status" help="Review priority for a dip" />
              <Th title="3-day dip chance" help="Chance readiness drops below usual" />
              <Th title="7-day injury score" help="Experimental; vs squad typical" />
              <Th title="Latest readiness" help="Last self-report, 1–10" />
              <Th title="Reporting" help="Share of last 7 days reported" />
              <th>Open</th>
            </tr>
          </thead>
          <tbody>
            {list.map((r) => (
              <tr key={r.athlete_id}>
                <td>
                  <button className="athlete-link" onClick={() => onSelect(r.athlete_id)}>
                    <PlayerAvatar athleteId={r.athlete_id} size={30} />
                    <PlayerName athleteId={r.athlete_id} />
                  </button>
                </td>
                <td>
                  <AvailabilityChip value={r.availability} />
                </td>
                <td>
                  <Badge status={r.status} />
                </td>
                <td>
                  <strong className="tabular">{pct(r.probability, 0)}</strong>
                  {r.probability == null && <small className="reason">{human(r.reasons[0] || "unavailable")}</small>}
                </td>
                <td>
                  <span className="tabular">{pct(r.injury?.probability, 1)}</span> <InjuryChip s={r.injury} />
                  {r.injury?.probability == null && r.injury?.reasons[0] && <small className="reason">{human(r.injury.reasons[0])}</small>}
                </td>
                <td>
                  <span className="tabular">{num(r.readiness_latest, 0)}</span> <span className="muted">/ 10</span>
                </td>
                <td>
                  <div className="adherence">
                    <span className="tabular">{pct(r.quality.wellness_adherence_7d)}</span>
                    <div aria-hidden="true">
                      <i style={{ width: pct(r.quality.wellness_adherence_7d) }} />
                    </div>
                  </div>
                </td>
                <td>
                  <button className="icon-button" aria-label={`Review ${identityFor(r.athlete_id).label} (${short(r.athlete_id)})`} onClick={() => onSelect(r.athlete_id)}>
                    <Eye size={18} aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {list.length === 0 && <Empty title="No players match">Change the search or filter.</Empty>}
    </Panel>
  );
}

/** Search the whole dataset (all teams) by name, shirt number, ID, team or position. Client-side over the roster. */
export function PlayerSearch({ dataset, onSelect }: { dataset: Dataset; onSelect: (id: string, teamId?: string) => void }) {
  const [q, setQ] = useState("");
  const [position, setPosition] = useState("");
  const roster = dataset.roster || [];
  const hits = useMemo(() => {
    const n = q.trim().toLowerCase();
    if (!n && !position) return [];
    return roster
      .filter((r) => (!position || r.position === position) && (!n || [r.name, r.athlete_id, r.team_name, `#${r.shirt_number}`].some((v) => v.toLowerCase().includes(n))))
      .slice(0, 40);
  }, [q, position, roster]);
  return (
    <Panel title="Find any player" sub={`Search all ${roster.length} players in ${dataset.counts.teams ?? dataset.teams.length} teams. Opening a player switches to their team.`}>
      <div className="table-controls">
        <label className="search">
          <Search size={16} aria-hidden="true" />
          <input aria-label="Search all players" placeholder="Name, #number, ID or team" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <select aria-label="Filter all players by position" value={position} onChange={(e) => setPosition(e.target.value)}>
          <option value="">Any position</option>
          {["Goalkeeper", "Defender", "Midfield", "Attack"].map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
      </div>
      {hits.length > 0 ? (
        <ul className="search-hits">
          {hits.map((r) => (
            <li key={r.athlete_id}>
              <button className="athlete-link" onClick={() => onSelect(r.athlete_id, r.team_id)}>
                <PlayerAvatar athleteId={r.athlete_id} size={26} />
                <PlayerName athleteId={r.athlete_id} withTeam />
              </button>
              <small className="muted">{r.position}</small>
            </li>
          ))}
        </ul>
      ) : (
        <p className="caption">{q || position ? "No players match." : "Type at least one letter, a shirt number such as #9, or pick a position."}</p>
      )}
    </Panel>
  );
}

export function SquadView({ squad, onSelect, tacticsPreview }: { squad: Squad; onSelect: (id: string) => void; tacticsPreview?: React.ReactNode }) {
  const n = squad.rows.length;
  const scored = squad.rows.filter((r) => r.probability != null);
  const average = scored.length ? scored.reduce((a, b) => a + (b.probability || 0), 0) / scored.length : null;
  const distribution = [
    { label: "0–20%", n: 0 },
    { label: "20–40%", n: 0 },
    { label: "40–60%", n: 0 },
    { label: "60–80%", n: 0 },
    { label: "80–100%", n: 0 },
  ];
  scored.forEach((r) => distribution[Math.min(4, Math.floor((r.probability || 0) * 5))].n++);
  const peak = Math.max(1, ...distribution.map((v) => v.n));
  const inj = squad.injury_counts || {};
  const av = squad.availability_counts || {};
  const typical = squad.rows.find((r) => r.injury?.typical_probability != null)?.injury?.typical_probability;
  return (
    <>
      <div className="stats four">
        <Stat label="Alert" value={squad.counts.ALERT} note={statusHelp.ALERT} kind="alert-stat" icon={<Bell size={19} aria-hidden="true" />} />
        <Stat label="Watch" value={squad.counts.WATCH} note={statusHelp.WATCH} kind="watch-stat" icon={<Eye size={19} aria-hidden="true" />} />
        <Stat label="Routine monitoring" value={squad.counts.ROUTINE} note={statusHelp.ROUTINE} kind="routine-stat" icon={<Activity size={19} aria-hidden="true" />} />
        <Stat
          label="Not enough data"
          value={squad.counts.INSUFFICIENT_DATA + squad.counts.MODEL_UNAVAILABLE}
          note={statusHelp.INSUFFICIENT_DATA}
          kind="insufficient-stat"
          icon={<ClipboardCheck size={19} aria-hidden="true" />}
        />
      </div>
      {squad.injury_counts && (
        <div className="stats three">
          <Stat
            label="Injury score elevated"
            value={inj.ELEVATED ?? 0}
            note={`Experimental 7-day score in the model's top 10%. Squad typical ≈ ${pct(typical, 1)}`}
            kind="watch-stat"
            icon={<HeartPulse size={19} aria-hidden="true" />}
          />
          <Stat label="Unavailable today" value={(av.injured ?? 0) + (av.ill ?? 0)} note={`${av.injured ?? 0} injured · ${av.ill ?? 0} ill (recorded yesterday)`} icon={<UserX size={19} aria-hidden="true" />} />
          <Stat label="Players in squad" value={n} note={`${scored.length} scored for readiness today`} icon={<Shield size={19} aria-hidden="true" />} />
        </div>
      )}
      <div className="overview-grid">
        <Panel
          title="Squad readiness over the last 4 weeks"
          sub="Average of the players' own 1–10 readiness reports each day"
          action={
            <span className="legend">
              <i aria-hidden="true" />
              Team average readiness
            </span>
          }
        >
          {squad.trend.length ? <ReadinessChart data={squad.trend} /> : <Empty title="No recent reports" />}
          <p className="caption">Higher is better. Days with few reports make the average less reliable.</p>
        </Panel>
        <Panel title="Who could be scored today" sub="At the selected morning cutoff">
          <div className="coverage-top">
            <div className="coverage-ring" style={{ "--coverage": `${n ? (scored.length / n) * 100 : 0}%` } as React.CSSProperties}>
              <div>
                <strong>
                  {scored.length}
                  <span>/{n}</span>
                </strong>
                <small>players scored</small>
              </div>
            </div>
            <div>
              <span className="eyebrow">Average 3-day dip chance</span>
              <strong className="coverage-prob">{pct(average, 0)}</strong>
              <small className="muted">Across scored players. A dip = readiness below the player's usual range.</small>
            </div>
          </div>
          <div className="distribution" role="list" aria-label="Number of players by 3-day dip chance">
            {distribution.map((b) => (
              <div key={b.label} role="listitem" aria-label={`${b.label}: ${b.n} players`}>
                <div className="distribution-track" aria-hidden="true">
                  <i style={{ height: `${Math.max(0, (b.n / peak) * 65)}px` }} />
                </div>
                <b>{b.n}</b>
                <small>{b.label}</small>
              </div>
            ))}
          </div>
          <p className="caption">Bars: how many players fall in each chance band. This is a readiness score, not an injury probability.</p>
        </Panel>
      </div>
      {tacticsPreview}
      <Roster rows={squad.rows} onSelect={onSelect} teamName={squad.team_name} />
      <div className="context-strip">
        <Shield size={18} aria-hidden="true" />
        <span>
          A player is scored only with enough recent reports: 14 in the last 28 days, at least 5 in the last 7, the latest within 2 days,
          and some day-to-day variation.
        </span>
      </div>
    </>
  );
}
