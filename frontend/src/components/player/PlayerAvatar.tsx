import { useId, useState } from "react";
import { identityFor, rosterEntry } from "../../adapters/players";
import type { PlayerIdentity } from "../../adapters/players";

const SHIRT =
  "M14 4 L8 6 L2 12 L6 18 L10 15.5 L10 37 L30 37 L30 15.5 L34 18 L38 12 L32 6 L26 4 Q20 9 14 4 Z";

/** Illustrative jersey avatar (not a photo or likeness). Decorative by default: pair it with a text label. */
export function JerseyMark({
  identity,
  size = 40,
  decorative = true,
}: {
  identity: PlayerIdentity;
  size?: number;
  decorative?: boolean;
}) {
  const uid = useId().replace(/:/g, "");
  const { base, trim, pattern } = identity.kit;
  const clip = `shirt-${uid}`;
  return (
    <svg
      className="jersey"
      viewBox="0 0 40 40"
      width={size}
      height={size}
      {...(decorative
        ? { "aria-hidden": true }
        : { role: "img", "aria-label": `${identity.label}: illustrative jersey avatar` })}
    >
      <defs>
        <clipPath id={clip}>
          <path d={SHIRT} />
        </clipPath>
      </defs>
      <path d={SHIRT} fill={base} />
      <g clipPath={`url(#${clip})`} fill={trim} opacity={0.9}>
        {pattern === "hoops" && (
          <>
            <rect x="0" y="17" width="40" height="4" />
            <rect x="0" y="26" width="40" height="4" />
          </>
        )}
        {pattern === "stripes" && (
          <>
            <rect x="13" y="0" width="3" height="40" />
            <rect x="19" y="0" width="3" height="40" />
            <rect x="25" y="0" width="3" height="40" />
          </>
        )}
        {pattern === "sash" && <path d="M6 10 L12 6 L36 34 L30 38 Z" />}
        {pattern === "halves" && <rect x="20" y="0" width="20" height="40" opacity={0.35} />}
      </g>
      <path d="M14 4 Q20 9 26 4" fill="none" stroke={trim} strokeWidth={1.6} />
      <path d={SHIRT} fill="none" stroke="rgba(0,0,0,.28)" strokeWidth={0.9} />
      {identity.shirtNumber != null && (
        <text
          x="20"
          y="30"
          textAnchor="middle"
          fontSize="11"
          fontWeight="700"
          fill={trim}
          fontFamily="'Barlow Condensed', sans-serif"
        >
          {identity.shirtNumber}
        </text>
      )}
    </svg>
  );
}

/** Photo when an owner mapping supplies a local asset; otherwise (or on error) the jersey mark. */
export function PlayerAvatar({
  athleteId,
  size = 40,
  decorative = true,
}: {
  athleteId: string;
  size?: number;
  decorative?: boolean;
}) {
  const identity = identityFor(athleteId);
  const [broken, setBroken] = useState(false);
  if (identity.photoAsset && !broken)
    return (
      <img
        className="player-photo"
        src={identity.photoAsset}
        width={size}
        height={size}
        alt={decorative ? "" : `${identity.label} photo`}
        onError={() => setBroken(true)}
      />
    );
  return (
    <span className="avatar-frame" style={{ width: size + 8, height: size + 8 }}>
      <JerseyMark identity={identity} size={size} decorative={decorative} />
    </span>
  );
}

/** Alias + source-ID block used in tables, cards, drawers. */
export function PlayerName({ athleteId, compact = false, withTeam = false }: { athleteId: string; compact?: boolean; withTeam?: boolean }) {
  const p = identityFor(athleteId);
  const position = rosterEntry(athleteId)?.position;
  return (
    <span className="player-name">
      <strong>{p.label}</strong>
      {!compact && (
        <small>
          {p.shirtNumber != null ? (
            <>
              #{p.shirtNumber} · {withTeam ? p.team : position}
            </>
          ) : (
            <>
              <span className="mono">{p.sourceShort}</span> · {p.team} source ID
            </>
          )}
        </small>
      )}
    </span>
  );
}
