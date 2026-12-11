import { useState } from "react";
import { Check, ClipboardCheck } from "lucide-react";
import { Badge, Empty, ErrorBox, Loading, useResource } from "../components/ui";
import { PlayerAvatar, PlayerName } from "../components/player/PlayerAvatar";
import { api, query } from "../services/api";
import { human, pct, statusHelp } from "../lib/format";
import { InjuryChip } from "./SquadOverview";
import type { Alert } from "../types";

const QUEUE_TEXT: Record<string, string> = {
  ALERT: "Readiness Alert",
  WATCH: "Readiness Watch",
  INJURY: "Injury score elevated",
};

function AlertRow({ row, onSelect, onSaved }: { row: Alert; onSelect: (id: string) => void; onSaved: () => void }) {
  const [note, setNote] = useState(row.review?.note || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <article className={`review-card ${row.status.toLowerCase()}`}>
      <div className="review-header">
        <button className="athlete-link" onClick={() => onSelect(row.athlete_id)}>
          <PlayerAvatar athleteId={row.athlete_id} size={30} />
          <PlayerName athleteId={row.athlete_id} />
        </button>
        <Badge status={row.status} />
        <span className="queue-score">
          <strong className="tabular">{pct(row.probability, 0)}</strong>
          <small>3-day dip chance</small>
        </span>
        {row.injury && (
          <span className="queue-score">
            <strong className="tabular">
              {pct(row.injury.probability, 1)} <InjuryChip s={row.injury} />
            </strong>
            <small>7-day injury score</small>
          </span>
        )}
        {row.review?.acknowledged && (
          <span className="reviewed">
            <Check size={15} aria-hidden="true" />
            Acknowledged
          </span>
        )}
      </div>
      <p className="muted">
        Why listed: {(row.queue_reasons || [row.status]).map((k) => QUEUE_TEXT[k] || human(k)).join(" + ")}
        {row.episode_start ? ` · since ${row.episode_start}` : ""} · 7-day reporting {pct(row.quality.wellness_adherence_7d)}
      </p>
      <p className="caption">{statusHelp[row.status]}</p>
      <label>
        Staff review note
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={2000}
          placeholder="Record an observation for this review episode…"
        />
      </label>
      <div className="button-row">
        <button
          className="button ghost small"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            setError("");
            try {
              await api(`/alerts/${row.alert_id}`, {
                method: "PATCH",
                body: JSON.stringify({ acknowledged: true, note }),
              });
              onSaved();
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <ClipboardCheck size={16} aria-hidden="true" />
          {busy ? "Saving…" : row.review ? "Save review" : "Acknowledge & save"}
        </button>
        <small className="muted">
          {row.review
            ? `Last saved ${new Date(row.review.updated_at).toLocaleString()}`
            : "Review never changes the model state."}
        </small>
      </div>
      {error && (
        <p role="alert" className="error-text">
          {error}
        </p>
      )}
    </article>
  );
}

export function AlertsView({ team, date, onSelect }: { team: string; date: string; onSelect: (id: string) => void }) {
  const [filter, setFilter] = useState("");
  const { data, error, loading, reload } = useResource<{ rows: Alert[] }>(
    `/alerts${query(team, date)}${filter ? "&status=" + filter : ""}`,
  );
  return (
    <>
      <div className="section-toolbar">
        <p>
          Players listed for a readiness Alert or Watch, or an elevated injury score. A review note records what staff decided; it never
          changes a score.
        </p>
        <select value={filter} aria-label="Filter alert queue" onChange={(e) => setFilter(e.target.value)}>
          <option value="">Everything to review</option>
          <option value="ALERT">Readiness Alert only</option>
          <option value="WATCH">Readiness Watch only</option>
          <option value="INJURY">Injury score elevated only</option>
        </select>
      </div>
      {error ? (
        <ErrorBox error={error} retry={reload} />
      ) : loading ? (
        <Loading />
      ) : data?.rows.length ? (
        <div className="review-grid">
          {data.rows.map((r) => (
            <AlertRow key={r.alert_id} row={r} onSelect={onSelect} onSaved={reload} />
          ))}
        </div>
      ) : (
        <Empty title="No matching review episodes">
          No strict Alert is not medical clearance. Check data quality and the squad’s Watch states.
        </Empty>
      )}
    </>
  );
}
