import React, { useEffect, useMemo, useState } from "react";
import {
  Bell,
  Database,
  FlaskConical,
  History as HistoryIcon,
  Info,
  LayoutDashboard,
  Menu,
  RefreshCw,
  Shield,
  Shirt,
  SlidersHorizontal,
  Users,
  X,
} from "lucide-react";
import { ErrorBox, Loading, useResource } from "./components/ui";
import { query } from "./services/api";
import { registerRoster } from "./adapters/players";
import { PlayerSearch, Roster, SquadView } from "./pages/SquadOverview";
import { AthleteView } from "./pages/AthleteView";
import { CheckinView } from "./pages/CheckinView";
import { AlertsView } from "./pages/AlertsView";
import { ReplayView } from "./pages/ReplayView";
import { ModelLab } from "./pages/ModelLab";
import { DatasetView } from "./pages/DatasetView";
import { TacticsPreview, TacticsWorkspace } from "./pages/TacticsWorkspace";
import type { Dataset, Squad } from "./types";

const nav = [
  { id: "/", label: "Squad overview", icon: LayoutDashboard },
  { id: "/athletes", label: "Athletes", icon: Users },
  { id: "/tactics", label: "Tactics board", icon: Shirt },
  { id: "/check-in", label: "Check-in & what-if", icon: SlidersHorizontal },
  { id: "/alerts", label: "Review queue", icon: Bell },
  { id: "/replay", label: "Season replay", icon: HistoryIcon },
  { id: "/model-lab", label: "Model lab", icon: FlaskConical },
  { id: "/data", label: "Dataset & methods", icon: Database },
];
const EVIDENCE_INDEX = 6;

const SUBTITLES: Record<string, string> = {
  "/": "Today's picture for one squad: who may need a check-in, who is unavailable, and how complete the reporting is.",
  "/athletes": "Find any player across all teams, or browse the selected squad.",
  "/tactics": "Plan a proposed XI and bench as a staff draft. Monitoring data is context, never a selection rule.",
  "/check-in": "Try a wellness check-in or a training/match change and see how the scores respond. Nothing is saved to history.",
  "/alerts": "Players the models suggest reviewing today, with space for staff notes.",
  "/replay": "Step through the season day by day, then reveal what actually happened next.",
  "/model-lab": "How well the models performed on data they never saw during training.",
  "/data": "Where the data comes from, what every field means, and how to plug in real club data.",
};

function BrandMark() {
  return (
    <svg viewBox="0 0 40 40" width="38" height="38" aria-hidden="true" className="brand-mark">
      <rect x="1" y="1" width="38" height="38" rx="9" fill="#154A32" />
      <rect x="6" y="9" width="28" height="22" rx="1.5" fill="none" stroke="#F3F8EB" strokeWidth="1.3" />
      <line x1="20" y1="9" x2="20" y2="31" stroke="#F3F8EB" strokeWidth="1.3" />
      <circle cx="20" cy="20" r="4.2" fill="none" stroke="#F3F8EB" strokeWidth="1.3" />
      <path d="M8 22 L13 22 L15.5 16 L19 26 L22 19 L24 22 L32 22" fill="none" stroke="#C8F05A" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

export function App() {
  const [route, setRoute] = useState(location.hash.slice(1) || "/");
  const [team, setTeam] = useState("");
  const [date, setDate] = useState("");
  const [selected, setSelected] = useState("");
  const [menu, setMenu] = useState(false);
  const { data: dataset, error: datasetError, reload: reloadDataset } = useResource<Dataset>("/dataset");
  // Register the dataset roster before any page renders player names.
  useMemo(() => registerRoster(dataset?.roster), [dataset]);
  useEffect(() => {
    if (!dataset) return;
    if (!team || !dataset.teams.includes(team)) setTeam(dataset.teams[0]);
    if (!date) setDate(dataset.default_as_of);
  }, [dataset, team, date]);
  const ready = !!dataset && !!team && !!date;
  const { data: squad, error: squadError, loading, reload } = useResource<Squad>(ready ? `/squad${query(team, date)}` : null);
  const { data: health } = useResource<{
    dataset_ready: boolean;
    model_ready: boolean;
    model_version: string | null;
    model_error: string | null;
    injury_model_ready?: boolean;
    source_type?: string;
  }>("/health");
  useEffect(() => {
    const h = () => {
      setRoute(location.hash.slice(1) || "/");
      setMenu(false);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  const go = (path: string) => {
    location.hash = path;
  };
  const select = (id: string, teamId?: string) => {
    setSelected(id);
    if (teamId && teamId !== team) setTeam(teamId);
    go("/athletes/" + encodeURIComponent(id));
  };
  const title = route.startsWith("/athletes/") ? "Athlete profile" : nav.find((x) => x.id === route)?.label || "Squad overview";
  const sandbox = route === "/check-in";
  const independent = route === "/model-lab" || route === "/data";
  const subtitle = route.startsWith("/athletes/")
    ? "One player's recent history, today's scores and what drove them."
    : SUBTITLES[route] || SUBTITLES["/"];
  const synthetic = dataset?.source_type === "synthetic";
  const teamName = (t: string) => dataset?.team_names?.[t] || t;
  return (
    <div className="app">
      <aside className={menu ? "sidebar open" : "sidebar"}>
        <a href="#/" className="brand">
          <BrandMark />
          <span>
            AthleteGuard <b>AI</b>
            <small>Performance workspace</small>
          </span>
        </a>
        <div className="workspace-label">Monitoring</div>
        <nav aria-label="Main navigation">
          {nav.map((item, i) => (
            <React.Fragment key={item.id}>
              {i === EVIDENCE_INDEX && <div className="workspace-label second">Evidence & methods</div>}
              <a
                className={
                  route === item.id || (item.id === "/athletes" && route.startsWith("/athletes/")) ? "nav-link active" : "nav-link"
                }
                aria-current={route === item.id ? "page" : undefined}
                href={"#" + item.id}
              >
                <item.icon size={19} aria-hidden="true" />
                <span>{item.label}</span>
                {item.id === "/alerts" && !!squad && squad.counts.ALERT + squad.counts.WATCH + (squad.injury_counts?.ELEVATED || 0) > 0 && (
                  <b aria-label={`${squad.counts.ALERT + squad.counts.WATCH} readiness reviews`}>{squad.counts.ALERT + squad.counts.WATCH}</b>
                )}
              </a>
            </React.Fragment>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-label">
            <span aria-hidden="true" />
            Local prototype
          </div>
          <p>
            {dataset?.label || "Loading dataset…"}
            <br />
            {synthetic ? `${dataset?.counts.athletes ?? ""} fictional players · ${dataset?.counts.teams ?? ""} teams` : "Club dataset"}
          </p>
          <div className="version">
            <Shield size={15} aria-hidden="true" />
            {health?.model_ready ? "Locked models loaded" : "Model unavailable"}
          </div>
        </div>
      </aside>
      {menu && <button className="scrim" aria-label="Close navigation" onClick={() => setMenu(false)} />}
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            <button className="icon-button mobile-menu" aria-label="Toggle navigation" aria-expanded={menu} onClick={() => setMenu(!menu)}>
              {menu ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
            </button>
            <span>Performance workspace</span>
            <span className="divider" aria-hidden="true">/</span>
            <strong>{title}</strong>
          </div>
          <div className="topbar-right">
            {synthetic && <span className="mode-label synthetic">Demo data</span>}
            <span className={`mode-label ${sandbox ? "sandbox" : ""}`}>{sandbox ? "Sandbox" : "Historical replay"}</span>
          </div>
        </header>
        <main>
          <div className="page-head">
            <div>
              <div className="eyebrow">Football · readiness & injury monitoring</div>
              <h1>{title}</h1>
              <p>{subtitle}</p>
            </div>
            {!independent && (
              <div className="global-controls">
                <label>
                  Team
                  <select aria-label="Select team" value={team} onChange={(e) => setTeam(e.target.value)}>
                    {(dataset?.teams || []).map((t) => (
                      <option key={t} value={t}>
                        {teamName(t)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Morning cutoff
                  <input
                    aria-label="Morning cutoff"
                    type="date"
                    value={date}
                    min={dataset?.min_date}
                    max={dataset?.max_date}
                    onChange={(e) => {
                      if (e.target.value) setDate(e.target.value);
                    }}
                  />
                  <small className="control-help">Scores use only data recorded before this morning</small>
                </label>
                <button className="icon-button refresh" aria-label="Refresh data" onClick={reload}>
                  <RefreshCw size={18} aria-hidden="true" />
                </button>
              </div>
            )}
          </div>
          {synthetic && (
            <div className="data-source-banner" role="note">
              <Database size={17} aria-hidden="true" />
              <span>
                <b>Demonstration data.</b> {dataset?.counts.athletes} fictional players in {dataset?.counts.teams} fictional teams, season{" "}
                {dataset?.season_label} ({dataset?.min_date} to {dataset?.max_date}). No real athlete is represented. Club data in the same
                format replaces it without changing this website; see Dataset & methods → Use your own data.
              </span>
            </div>
          )}
          <div className="prototype-banner">
            <Info size={16} aria-hidden="true" />
            <span>Decision-support research prototype; not a diagnosis, medical clearance or prescription.</span>
            <span className="horizon">3-day readiness · 7-day injury horizons</span>
          </div>
          {datasetError ? (
            <ErrorBox error={datasetError} retry={reloadDataset} />
          ) : !dataset || !ready ? (
            <Loading label="Loading dataset…" />
          ) : route === "/data" ? (
            <DatasetView data={dataset} />
          ) : route === "/model-lab" ? (
            <ModelLab />
          ) : route.startsWith("/athletes/") ? (
            <AthleteView
              key={route + date}
              id={decodeURIComponent(route.split("/")[2])}
              date={date}
              onSandbox={() => {
                setSelected(decodeURIComponent(route.split("/")[2]));
                go("/check-in");
              }}
              onModelLab={() => go("/model-lab")}
            />
          ) : route === "/alerts" ? (
            <AlertsView team={team} date={date} onSelect={select} />
          ) : squadError ? (
            <ErrorBox error={squadError} retry={reload} />
          ) : loading || !squad ? (
            <Loading />
          ) : route === "/check-in" ? (
            <CheckinView key={team} rows={squad.rows} date={date} selected={selected} />
          ) : route === "/replay" ? (
            <ReplayView squad={squad} date={date} setDate={setDate} dates={dataset.available_dates[team] || []} />
          ) : route === "/tactics" ? (
            <TacticsWorkspace key={`${team}|${date}`} squad={squad} team={team} date={date} onProfile={select} />
          ) : route === "/athletes" ? (
            <>
              <PlayerSearch dataset={dataset} onSelect={select} />
              <Roster rows={squad.rows} onSelect={select} teamName={teamName(team)} />
            </>
          ) : (
            <SquadView
              squad={squad}
              onSelect={select}
              tacticsPreview={<TacticsPreview key={`${team}|${date}`} squad={squad} team={team} date={date} onOpen={() => go("/tactics")} />}
            />
          )}
          <footer>
            <span>
              <Shield size={14} aria-hidden="true" />
              AthleteGuard AI · Research prototype
            </span>
            <span>
              {health?.model_version || "No locked model"} · {sandbox ? "Isolated sandbox" : dataset?.label || ""}
            </span>
          </footer>
        </main>
      </div>
    </div>
  );
}
