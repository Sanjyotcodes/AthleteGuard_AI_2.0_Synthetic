"""Phase 2: conditional time-series simulator for a fictional elite women's football population.

Inputs: data/synthetic/generator_config.json (assumptions, scale, seed) and data/synthetic/fitted_params.json
(aggregates from SoccerMon TeamA 2020 and Caribou DK1 2020-2023). Writes relational tables to
data/synthetic/<run>/ and generator-internal truth to data/synthetic/<run>/_internal/ (never served or modelled).

Run: python -m synth.generate --profile debug [--scenario default|null_injury|strong_injury] [--seed N]
"""
import argparse
import copy
import hashlib
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.stats import norm

from ml.common import save_json
from synth import names
from synth.common import SYNTHETIC, assert_not_source_data

POSITIONS = ['Goalkeeper', 'Defender', 'Midfield', 'Attack']
BASE_SQUAD = {'Goalkeeper': 2, 'Defender': 6, 'Midfield': 6, 'Attack': 4}
AREA = {'knee': 'knee', 'foot': 'foot_ankle', 'leg': 'leg', 'thigh': 'thigh', 'groin_hip': 'hip_groin', 'stomach_back': 'trunk', 'head_neck': 'head_neck'}
SYMPTOMS = ['sore throat', 'fever', 'cough', 'nausea', 'headache', 'cold']
VERSION = 'syn-0.1.0'


def load_inputs():
    config = json.loads((SYNTHETIC / 'generator_config.json').read_text())
    params = json.loads((SYNTHETIC / 'fitted_params.json').read_text())
    return config, params


def apply_scenario(config, scenario):
    """Named assumption scenarios for sensitivity analysis. Never changes fitted SM/CA parameters."""
    c = copy.deepcopy(config)
    a = {x['id']: x for x in c['assumptions']}
    a3, a6 = a['A3']['default'], a['A6']['default']
    rr_keys = ['acute_load_spike_rr', 'congestion_rr', 'prior_injury_rr', 'recent_return_rr']
    if scenario == 'null_injury':
        for k in rr_keys: a3[k] = 1.0
        a3['player_frailty_sd'] = 0.0; a6['hazard_rr_per_minus_1sd_readiness'] = 1.0
    elif scenario == 'strong_injury':
        for k in rr_keys: a3[k] = a3[k] ** 2
        a6['hazard_rr_per_minus_1sd_readiness'] = a6['hazard_rr_per_minus_1sd_readiness'] ** 2
    elif scenario != 'default':
        raise ValueError(f'unknown scenario {scenario}')
    c['scenario_id'] = scenario
    return c


class Sampler:
    def __init__(self, rng, levels):
        self.rng, self.levels = rng, np.asarray(levels)

    def grid(self, grid, size=None, u=None):
        u = self.rng.random(size) if u is None else u
        return np.interp(u, self.levels, grid)

    def pmf(self, pmf, size=None):
        keys = list(pmf); p = np.array([pmf[k] for k in keys], dtype=float); p /= p.sum()
        idx = self.rng.choice(len(keys), size=size, p=p)
        return np.array(keys, dtype=object)[idx]

    @staticmethod
    def pmf_inverse(pmf, u):
        keys = list(pmf); cdf = np.cumsum([pmf[k] for k in keys]); cdf /= cdf[-1]
        return np.array(keys, dtype=object)[np.searchsorted(cdf, np.clip(u, 0, 1 - 1e-12))]


class Generator:
    def __init__(self, config, params, profile, seed):
        self.cfg, self.p = config, params
        self.sm, self.ca = params['soccermon'], params['caribou']
        self.a = {x['id']: x['default'] for x in config['assumptions']}
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.s = Sampler(self.rng, params['quantile_levels'])
        sc = config['scale']['profiles'][profile]
        # The timeline is exactly `days` long; the first `warmup_days` (pre-season) are flagged is_warmup and are
        # excluded from model fitting/evaluation because rolling histories are still filling up.
        self.n_players, self.days = sc['players'], sc['days']
        self.warmup = config['scale']['warmup_days']
        self.dates = pd.date_range(config['timeline']['start_date'], periods=self.days, freq='D')
        self.fields = self.sm['field_order']

    # ------------------------------------------------------------------ population
    def build_population(self):
        n_teams = max(1, round(self.n_players / 24))
        sizes = np.full(n_teams, self.n_players // n_teams); sizes[: self.n_players % n_teams] += 1
        team_ids = [f'AG-SYN-T{i + 1:02d}' for i in range(n_teams)]
        teams = pd.DataFrame({'team_id': team_ids, 'team_name': names.team_names(n_teams), 'is_synthetic': True})
        rows = []
        pos_pmf = self.ca['position_pmf']
        for t, size in zip(team_ids, sizes):
            counts = dict(BASE_SQUAD)
            extra = size - sum(counts.values())
            if extra < 0:
                raise ValueError('squad smaller than minimum positional base (18)')
            for pos in self.s.pmf(pos_pmf, extra):
                counts[pos] += 1
            for pos in POSITIONS:
                rows += [{'team_id': t, 'position': pos}] * counts[pos]
        pl = pd.DataFrame(rows)
        n = len(pl)
        pl.insert(0, 'player_id', [f'AG-SYN-{i + 1:06d}' for i in range(n)])
        pl['player_name'] = names.player_names(self.rng, n)
        pl = pl.merge(teams[['team_id', 'team_name']], on='team_id')
        age = np.clip(self.s.grid(self.ca['age_grid'], n), 17, 36)
        pl['date_of_birth'] = (self.dates[0] - pd.to_timedelta(np.round(age * 365.25), unit='D')).normalize()
        pl['height_cm'] = np.round(np.clip(self.rng.normal(self.cfg['cohort']['height_cm']['mean'], self.cfg['cohort']['height_cm']['sd'], n), 150, 190), 1)
        pl['preferred_foot'] = [self.s.pmf(self.ca['foot_pmf_by_position'][p], 1)[0] for p in pl.position]
        pl['sub_position'] = [self.s.pmf(self.ca['sub_position_pmf_by_position'][p], 1)[0] for p in pl.position]
        pl['is_synthetic'] = True
        self.players, self.teams = pl, teams
        self.team_idx = pl.team_id.map({t: i for i, t in enumerate(team_ids)}).to_numpy()
        self._latent(pl)

    def _latent(self, pl):
        n, rng, s = len(pl), self.rng, self.s
        F = len(self.fields)
        fp_ = [self.sm['fields'][f] for f in self.fields]
        att = np.array([fp['rounding_attenuation'] for fp in fp_])
        # Latent targets corrected for rounding noise added at discretisation.
        a1 = np.minimum(0.95, np.array([fp['phi_lag1'] for fp in fp_]) / att)
        a7 = np.minimum(0.9, np.maximum(0, np.array([fp['acf_lag7'] for fp in fp_])) / att)
        self.phi_slow = 0.95
        self.w_slow = np.clip(a7 / self.phi_slow ** 7, 0, 0.9)
        self.phi_fast = np.clip((a1 - self.w_slow * self.phi_slow) / (1 - self.w_slow), 0, 0.95)
        self.beta = np.clip(np.array([fp['load_beta'] for fp in fp_]) / np.sqrt(att), -0.9, 0.9)
        corr = np.array(self.sm['within_corr']) / np.sqrt(np.outer(att, att)); np.fill_diagonal(corr, 1)
        w_, v_ = np.linalg.eigh(corr); corr = v_ @ np.diag(np.clip(w_, 1e-3, None)) @ v_.T
        d_ = np.sqrt(np.diag(corr)); corr = corr / np.outer(d_, d_)
        self.chol = np.linalg.cholesky(corr)
        # Re-centre so absence/recovery shifts (A6) do not lower long-run means already containing real injured days.
        a3, a4, a5, a6 = self.a['A3'], self.a['A4'], self.a['A5'], self.a['A6']
        inj_rate = a3['base_onsets_per_player_season'] * np.exp(a3['player_frailty_sd'] ** 2 / 2) * 1.15
        lmean = lambda med, sg: med * np.exp(sg ** 2 / 2)
        sev = self.sm['complaints']['severity_pmf']
        inj_dur = sev.get('minor', 0) * lmean(a4['minor_median_days'], a4['sigma']) + sev.get('major', 0) * lmean(a4['major_median_days'], a4['sigma'])
        rec = 0.5 * a6['recovery_days']
        self.absence_fraction = (inj_rate * (inj_dur + rec) + a5['episodes_per_player_season'] * (lmean(a5['median_days'], a5['sigma']) + rec)) / 365.25
        self.mu = np.zeros((n, F)); self.sd = np.zeros((n, F))
        for j, f in enumerate(self.fields):
            fp = fp_[j]
            self.sd[:, j] = s.grid(fp['within_sd_grid'], n) * np.sqrt(att[j])
            self.mu[:, j] = rng.normal(fp['grand_mean'], fp['between_sd'], n) - a6['absence_shift_sd'].get(f, 0) * self.absence_fraction * self.sd[:, j]
        # Discretisation thresholds: population quantiles matched to SM level proportions (keeps rank order, fixes bounded/skewed shapes).
        self.cuts = {}
        for j, f in enumerate(self.fields):
            pm = fp_[j].get('level_pmf')
            if pm:
                levels = np.array(sorted(float(k) for k in pm)); probs = np.array([pm[str(k) if str(k) in pm else str(int(k)) if str(int(k)) in pm else f'{k}'] for k in levels])
                total_sd = np.sqrt(fp_[j]['between_sd'] ** 2 + np.mean(self.sd[:, j] ** 2))
                cuts = fp_[j]['grand_mean'] + total_sd * norm.ppf(np.cumsum(probs / probs.sum())[:-1])
                self.cuts[j] = (levels, cuts)
        # Real reporting rates already include absent periods; undo the A7 multiplier on average so long-run rates match SM.
        rep_fix = 1 - self.absence_fraction * (1 - self.a['A7']['reporting_multiplier'])
        u = rng.random(n)
        self.p_rr = np.clip(s.grid(self.sm['reporting']['p_rr_grid'], u=u) / rep_fix, 0, 0.99)
        gm = dict(self.sm['reporting']['gap_mixture'])
        gm['return_prob_short'] = min(0.99, gm['return_prob_short'] / rep_fix); gm['return_prob_long'] = min(0.99, gm['return_prob_long'] / rep_fix)
        self.gap_mix = gm
        tr = self.sm['training']
        wd = np.array(tr['session_rate_by_weekday'])
        self.team_train_prob = self.a['A8']['busiest_weekday_training_prob'] * wd / wd.max()
        self.log_prop = np.clip(s.grid(tr['per_athlete_session_rate_grid'], n) / self.team_train_prob.mean(), 0.05, 1.0)
        u = rng.random(n)
        self.load_mean = s.grid(tr['athlete_load_mean_grid'], u=u)
        self.load_sd = s.grid(tr['athlete_load_sd_grid'], u=u)
        self.intensity = self.load_mean / np.median(tr['athlete_load_mean_grid'])
        self.start_prop = np.array([s.grid(self.ca['start_share_grid_by_position'][p], 1)[0] for p in pl.position])
        self.frailty = np.exp(rng.normal(0, self.a['A3']['player_frailty_sd'], n)) if self.a['A3']['player_frailty_sd'] > 0 else np.ones(n)
        cp = self.sm['complaints']
        self.complainer = rng.random(n) < cp['share_athletes_with_any']
        self.latent_table = pd.DataFrame({'player_id': pl.player_id, **{f'baseline_mean_{f}': self.mu[:, j] for j, f in enumerate(self.fields)},
                                          **{f'baseline_sd_{f}': self.sd[:, j] for j, f in enumerate(self.fields)},
                                          'latent_p_report_after_report': self.p_rr,
                                          'latent_session_log_propensity': self.log_prop, 'latent_load_mean': self.load_mean,
                                          'latent_start_propensity': self.start_prop, 'hazard_frailty': self.frailty, 'latent_complainer': self.complainer})

    # ------------------------------------------------------------------ fixtures
    def build_fixtures(self):
        rows, fid = [], 0
        n_teams = len(self.teams)
        # Competition windows come from config (e.g. 2025/26: league Aug-May with a winter break, like DK1).
        for window in self.cfg['timeline']['competition_windows']:
            start, end = pd.Timestamp(window['start']), pd.Timestamp(window['end'])
            if end < self.dates[0] or start > self.dates[-1]:
                continue
            n_matches = int(round(np.median(self.ca['matches_per_team_season_grid'])))
            rounds = int(round(n_matches * (1 - self.ca['non_league_share'])))
            brk = int(min(self.s.grid(self.ca['longest_gap_grid'], 1)[0], 75))
            # Two halves around a winter break centred on the configured date (DK1-style autumn-spring season);
            # league rounds are spread across each half with +/-2 day jitter and at least 3 days between rounds.
            centre = pd.Timestamp(window.get('break_centre', start + (end - start) / 2))
            b0, b1 = centre - pd.Timedelta(days=brk // 2), centre + pd.Timedelta(days=brk - brk // 2)
            n1 = (rounds + 1) // 2
            dates = []
            for (lo, hi), k in [((start, b0), n1), ((b1, end), rounds - n1)]:
                pos = np.linspace(0, (hi - lo).days, k).round() if k > 1 else np.array([0.0])
                pos = np.clip(pos + self.rng.integers(-2, 3, k), 0, (hi - lo).days)
                for p_ in np.sort(pos):
                    d = lo + pd.Timedelta(days=int(p_))
                    if not dates or (d - dates[-1]).days >= 3:
                        dates.append(d)
            break_window = (b0, b1)
            self.break_windows = getattr(self, 'break_windows', []) + [tuple(str(x.date()) for x in break_window)]
            schedule = round_robin(n_teams)
            team_days = {t: set() for t in range(n_teams)}
            for r, day in enumerate(dates):
                if day > end:
                    break
                for h, a_ in schedule[r % len(schedule)]:
                    if h is None and a_ is None:
                        continue
                    fid += 1
                    for team, opp, home in [(h, a_, r % 2 == 0), (a_, h, r % 2 == 1)]:
                        if team is None:
                            continue
                        rows.append({'fixture_id': f'AG-SYN-F{fid:06d}', 'team_id': self.teams.team_id[team], 'match_date': day,
                                     'competition_type': 'league', 'home': home,
                                     'opponent': self.teams.team_name[opp] if opp is not None else names.OPPONENTS[3]})
                        team_days[team].add(day)
            # Non-league fixtures per team (cup/other), respecting >= 3 rest days.
            for t in range(n_teams):
                k = max(0, int(round(self.s.grid(self.ca['matches_per_team_season_grid'], 1)[0])) - rounds)
                tries = 0
                while k > 0 and tries < 500:
                    tries += 1
                    day = start + pd.Timedelta(days=int(self.rng.integers(0, (end - start).days)))
                    in_break = break_window[0] < day < break_window[1]
                    if not in_break and all(abs((day - x).days) >= 3 for x in team_days[t]):
                        fid += 1; team_days[t].add(day); k -= 1
                        rows.append({'fixture_id': f'AG-SYN-F{fid:06d}', 'team_id': self.teams.team_id[t], 'match_date': day,
                                     'competition_type': 'cup' if self.rng.random() < 0.6 else 'other', 'home': bool(self.rng.random() < .5),
                                     'opponent': names.OPPONENTS[int(self.rng.integers(0, 3))]})
        fx = pd.DataFrame(rows, columns=['fixture_id', 'team_id', 'match_date', 'competition_type', 'home', 'opponent'])
        fx = fx[(fx.match_date >= self.dates[0]) & (fx.match_date <= self.dates[-1])].sort_values(['team_id', 'match_date']).reset_index(drop=True)
        fx['is_synthetic'] = True
        self.fixtures = fx
        self.match_today = {}
        for r in fx.itertuples():
            self.match_today.setdefault(int((r.match_date - self.dates[0]).days), []).append((int(np.flatnonzero(self.teams.team_id == r.team_id)[0]), r.fixture_id))

    # ------------------------------------------------------------------ helpers
    def _session_draws(self, k, weekday, players):
        """k sessions for given players (array), returns duration, rpe via Gaussian copula with SM rank correlation."""
        tr = self.sm['training']; rho = tr['rpe_duration_rank_corr']
        z1 = self.rng.standard_normal(k); z2 = rho * z1 + np.sqrt(1 - rho ** 2) * self.rng.standard_normal(k)
        dur = self.s.grid(tr['duration_grid'], u=norm.cdf(z1)) * tr['load_factor_by_weekday'][weekday] ** 0.5 * self.intensity[players] ** 0.5
        dur = np.clip(np.round(dur / 5) * 5, 5, 180)
        rpe = self.s.pmf_inverse(tr['rpe_pmf'], norm.cdf(z2)).astype(int)
        return dur.astype(int), rpe

    def _select(self, team, fixture_id, d, available):
        """Lineup, substitutions and minutes for one team fixture. Returns per-player rows."""
        squad = np.flatnonzero(self.team_idx == team)
        avail = squad[available[squad]]
        score = self.start_prop[avail] + self.rng.gumbel(0, 0.08, len(avail))
        order = avail[np.argsort(-score)]
        pos = self.players.position.to_numpy()
        # Formation drawn around DK1 mean starters per position (e.g. D 4.3, M 3.1, A 2.6).
        mean = self.ca['starters_per_position_mean']
        n_d = 4 + int(self.rng.random() < mean['Defender'] - 4); n_a = 2 + int(self.rng.random() < mean['Attack'] - 2)
        slots = {'Goalkeeper': 1, 'Defender': n_d, 'Midfield': 10 - n_d - n_a, 'Attack': n_a}
        starters = []
        for p_, n_ in slots.items():
            starters += [i for i in order if pos[i] == p_][:n_]
        for i in order:  # fill shortages from any outfield player
            if len(starters) >= 11: break
            if i not in starters and pos[i] != 'Goalkeeper': starters.append(i)
        rest = [i for i in order if i not in starters]
        bench = rest[: self.cfg['cohort']['matchday_bench_size']['value']]
        gks = [i for i in rest if pos[i] == 'Goalkeeper']
        if gks and not any(pos[i] == 'Goalkeeper' for i in bench) and bench:
            bench[-1] = gks[0]
        k = min(int(self.s.pmf(self.ca['subs_used_pmf'], 1)[0]), len([i for i in bench if pos[i] != 'Goalkeeper']))
        f90 = self.ca['full90_by_position']
        out_w = np.array([(1 - f90[pos[i]]) / np.sqrt(f90[pos[i]]) for i in starters])  # between linear and odds weighting; matched to DK1 full-90 shares
        off = list(self.rng.choice(starters, size=k, replace=False, p=out_w / out_w.sum())) if k else []
        on = [i for i in bench if pos[i] != 'Goalkeeper'][:k]
        minutes = {i: 90 for i in starters}
        for o, s_ in zip(off, on):
            sub = int(np.clip(round(self.s.grid(self.ca['sub_minutes_grid'], 1)[0]), 1, 89))
            minutes[o] = 90 - sub; minutes[s_] = sub
        rows = []
        for i in squad:
            if not available[i]: role, mins = 'unavailable', 0
            elif i in starters: role, mins = 'starter', minutes[i]
            elif i in on: role, mins = 'sub_used', minutes[i]
            elif i in bench: role, mins = 'unused_sub', 0
            else: role, mins = 'not_selected', 0
            rates = self.ca['per90'][pos[i]]
            counts = {c: int(self.rng.poisson(rates[c] * mins / 90)) if mins else 0 for c in ['goals', 'assists', 'yellow_cards']}
            counts['red_cards'] = int(self.rng.random() < rates['red_cards'] * mins / 90) if mins else 0
            rows.append({'fixture_id': fixture_id, 'team_id': self.teams.team_id[team], 'player_id': self.players.player_id[i],
                         'match_date': self.dates[d], 'match_role': role, 'starter': role == 'starter', 'minutes_played': mins, **counts})
        return rows

    # ------------------------------------------------------------------ simulation
    def simulate(self):
        n, D, F = len(self.players), self.days, len(self.fields)
        rng, a3, a4, a5, a6, a7 = self.rng, self.a['A3'], self.a['A4'], self.a['A5'], self.a['A6'], self.a['A7']
        fi = {f: j for j, f in enumerate(self.fields)}
        e_slow = rng.standard_normal((n, F)) @ self.chol.T
        e_fast = rng.standard_normal((n, F)) @ self.chol.T
        e = np.sqrt(self.w_slow) * e_slow + np.sqrt(1 - self.w_slow) * e_fast
        gap_short = np.ones(n, bool)
        load_true = np.zeros((D, n)); minutes = np.zeros((D, n)); match_flag = np.zeros((D, n), bool)
        injured_until = np.full(n, -1); ill_until = np.full(n, -1); last_return = np.full(n, -10 ** 6)
        prior_inj = np.zeros(n, int); recovery_left = np.zeros(n)
        reported_prev = rng.random(n) < 0.7
        comp_left = np.zeros(n, int); comp_site = np.full(n, None, dtype=object); comp_sev = np.full(n, None, dtype=object)
        inj_site = np.full(n, None, dtype=object); inj_sev = np.full(n, None, dtype=object)
        steps = np.array([self.sm['fields'][f]['step'] for f in self.fields])
        lo = np.array([(self.sm['fields'][f]['observed_range'] if f == 'sleep_duration_hours' else self.sm['fields'][f]['scale'])[0] for f in self.fields])
        hi = np.array([(self.sm['fields'][f]['observed_range'] if f == 'sleep_duration_hours' else self.sm['fields'][f]['scale'])[1] for f in self.fields])
        out_report, out_status, out_vals, out_inj, out_loc, out_sev, out_ill = [], [], [], [], [], [], []
        shift_sd = a6['absence_shift_sd']; rec_days = a6['recovery_days']
        base_inj, base_ill = a3['base_onsets_per_player_season'] / 365.25, a5['episodes_per_player_season'] / 365.25
        sev_pmf = self.sm['complaints']['severity_pmf']; site_pmf = self.sm['complaints']['site_pmf']
        min_rpe = self.a['A10']['min_match_rpe']
        match_rpe = {k: v for k, v in self.sm['training']['rpe_pmf'].items() if int(k) >= min_rpe}
        comp_rate = self.sm['complaints']['episodes_per_complainer_year'] / 365.25
        sess_rows, app_rows, inj_rows, ill_rows, truth_rows = [], [], [], [], []
        sid = 0
        for d in range(D):
            date = self.dates[d]; wd = date.dayofweek
            # --- onsets (hazard uses only state up to yesterday)
            free = (injured_until <= d) & (ill_until <= d)
            rr = self.frailty.copy()
            if d >= 28:
                m7, m28 = load_true[d - 7:d].mean(0), load_true[d - 28:d].mean(0)
                rr *= np.where((m28 > 0) & (m7 / np.where(m28 > 0, m28, 1) > a3['acute_load_spike_acwr']), a3['acute_load_spike_rr'], 1.0)
            rr *= np.where(match_flag[max(0, d - 14):d].sum(0) >= a3['congestion_matches_14d'], a3['congestion_rr'], 1.0)
            rr *= np.where(prior_inj > 0, a3['prior_injury_rr'], 1.0)
            rr *= np.where(d - last_return <= a3['recent_return_days'], a3['recent_return_rr'], 1.0)
            rr *= a6['hazard_rr_per_minus_1sd_readiness'] ** (-np.clip(e[:, fi['readiness']], -3, 3))
            onset = free & (rng.random(n) < 1 - np.exp(-base_inj * rr))
            for i in np.flatnonzero(onset):
                sev = self.s.pmf(sev_pmf, 1)[0]
                med = a4['minor_median_days'] if sev == 'minor' else a4['major_median_days']
                dur = max(1, int(round(rng.lognormal(np.log(med), a4['sigma']))))
                site = self.s.pmf(site_pmf, 1)[0]
                area = next(v for k, v in AREA.items() if k in site)
                injured_until[i] = d + dur; prior_inj[i] += 1; inj_site[i] = site; inj_sev[i] = sev
                inj_rows.append({'player_id': self.players.player_id[i], 'team_id': self.players.team_id[i], 'injury_onset_date': date,
                                 'injury_body_area': area, 'self_report_site': site, 'severity': sev, 'days_missed': dur,
                                 'return_date': date + pd.Timedelta(days=dur), 'censored_at_end': d + dur >= D})
                truth_rows.append({'player_id': self.players.player_id[i], 'date': date, 'event': 'injury_onset', 'hazard_rr': float(rr[i])})
            free = (injured_until <= d) & (ill_until <= d)
            ill_on = free & (rng.random(n) < 1 - np.exp(-base_ill))
            for i in np.flatnonzero(ill_on):
                dur = max(1, int(round(rng.lognormal(np.log(a5['median_days']), a5['sigma']))))
                ill_until[i] = d + dur
                ill_rows.append({'player_id': self.players.player_id[i], 'team_id': self.players.team_id[i], 'illness_onset_date': date,
                                 'days_ill': dur, 'symptoms': ', '.join(rng.choice(SYMPTOMS, size=int(rng.integers(1, 3)), replace=False)),
                                 'censored_at_end': d + dur >= D})
            injured = injured_until > d; ill = (ill_until > d) & ~injured
            available = ~injured & ~ill
            returned = (injured_until == d) | (ill_until == d)
            last_return[injured_until == d] = d
            recovery_left[returned] = rec_days
            # --- matches
            playing_team = np.zeros(len(self.teams), bool)
            for team, fixture in self.match_today.get(d, []):
                playing_team[team] = True
                rows = self._select(team, fixture, d, available)
                app_rows += rows
                for r in rows:
                    if r['minutes_played'] > 0:
                        i = int(r['player_id'][-6:]) - 1
                        minutes[d, i] = r['minutes_played']; match_flag[d, i] = True
            # --- training (true sessions; logging decides what is exported)
            trains_team = rng.random(len(self.teams)) < self.team_train_prob[wd]
            for i in np.flatnonzero(match_flag[d]):
                rpe = int(self.s.pmf(match_rpe, 1)[0]); dur = int(minutes[d, i])
                logged = rng.random() < self.log_prop[i]
                sid += 1; load_true[d, i] += rpe * dur
                sess_rows.append((sid, i, d, 'match', dur, rpe, logged))
            trainers = np.flatnonzero(available & ~match_flag[d] & trains_team[self.team_idx])
            if len(trainers):
                k_per = self.s.pmf(self.sm['training']['sessions_per_day_pmf'], len(trainers)).astype(int)
                who = np.repeat(trainers, k_per)
                dur, rpe = self._session_draws(len(who), wd, who)
                logged_player = rng.random(len(trainers)) < self.log_prop[trainers]
                logged = np.repeat(logged_player, k_per)
                np.add.at(load_true[d], who, dur * rpe)
                for w, du, rp, lg in zip(who, dur, rpe, logged):
                    sid += 1; sess_rows.append((sid, int(w), d, 'training', int(du), int(rp), bool(lg)))
            # --- wellness latent update: yesterday's load response only on days with load (SM: rest days ~no effect)
            e_slow = self.phi_slow * e_slow + np.sqrt(1 - self.phi_slow ** 2) * (rng.standard_normal((n, F)) @ self.chol.T)
            e_fast = self.phi_fast * e_fast + np.sqrt(1 - self.phi_fast ** 2) * (rng.standard_normal((n, F)) @ self.chol.T)
            e = np.sqrt(self.w_slow) * e_slow + np.sqrt(1 - self.w_slow) * e_fast
            if d > 0:
                y = load_true[d - 1]
                z = np.where(y > 0, np.clip((y - self.load_mean) / self.load_sd, -2.5, 3), 0.0)
            else:
                z = np.zeros(n)
            v = np.sqrt(1 - self.beta ** 2) * e + self.beta * z[:, None]
            absent = injured | ill
            factor = np.where(absent, 1.0, np.where(recovery_left > 0, recovery_left / rec_days, 0.0))
            for f, s_ in shift_sd.items():
                v[:, fi[f]] += s_ * factor
            recovery_left = np.maximum(0, recovery_left - (~absent))
            raw = self.mu + self.sd * v
            vals = np.clip(np.round(raw / steps) * steps, lo, hi)
            for j, (levels, cuts) in self.cuts.items():
                vals[:, j] = levels[np.searchsorted(cuts, raw[:, j])]
            # --- reporting (Markov with player propensity; reduced while absent)
            # Missed-report gaps are short lapses or longer absences (two-type mixture fitted on SM gap lengths).
            p_miss_return = np.where(gap_short, self.gap_mix['return_prob_short'], self.gap_mix['return_prob_long'])
            p = np.where(reported_prev, self.p_rr, p_miss_return) * np.where(absent, a7['reporting_multiplier'], 1.0)
            reported = rng.random(n) < p
            new_gap = reported_prev & ~reported
            gap_short = np.where(new_gap, rng.random(n) < self.gap_mix['p_short'], gap_short)
            reported_prev = reported
            # --- background complaints (A9) and injury self-reports
            new_c = self.complainer & (comp_left == 0) & (rng.random(n) < comp_rate)
            for i in np.flatnonzero(new_c):
                comp_left[i] = 1 + rng.geometric(1 / self.a['A9']['episode_mean_days']); comp_site[i] = self.s.pmf(site_pmf, 1)[0]; comp_sev[i] = self.s.pmf(sev_pmf, 1)[0]
            complaint = comp_left > 0
            comp_left = np.maximum(0, comp_left - 1)
            inj_rep = reported & injured & (rng.random(n) < 0.7)
            any_rep = reported & (inj_rep | complaint)
            out_report.append(reported); out_status.append(np.where(injured, 'injured', np.where(ill, 'ill', 'available')))
            out_vals.append(np.where(reported[:, None], vals, np.nan)); out_inj.append(any_rep); out_ill.append(reported & ill)
            out_loc.append(np.where(any_rep, np.where(inj_rep, inj_site, comp_site), None))
            out_sev.append(np.where(any_rep, np.where(inj_rep, inj_sev, comp_sev), None))
        well = {'report': out_report, 'status': out_status, 'vals': out_vals, 'inj': out_inj, 'loc': out_loc, 'sev': out_sev, 'ill': out_ill}
        self._assemble(well, sess_rows, app_rows, inj_rows, ill_rows, truth_rows, load_true)

    def _assemble(self, well, sess_rows, app_rows, inj_rows, ill_rows, truth_rows, load_true):
        pid = self.players.player_id.to_numpy()
        n, D = len(pid), self.days
        vals = np.stack(well['vals'])  # (D, n, F)
        w = pd.DataFrame({'player_id': np.tile(pid, D), 'date': np.repeat(self.dates, n),
                          'wellness_report_present': np.concatenate(well['report']), 'availability_status': np.concatenate(well['status']),
                          **{f: vals[:, :, j].reshape(-1) for j, f in enumerate(self.fields)},
                          'injury_report_present': np.concatenate(well['inj']), 'self_reported_injury_location': np.concatenate(well['loc']),
                          'self_reported_injury_severity': np.concatenate(well['sev']), 'illness_report_present': np.concatenate(well['ill'])})
        w['fatigue_burden'] = 6 - w.fatigue
        s = pd.DataFrame(sess_rows, columns=['session_id', 'player_id', 'date', 'session_type', 'duration_min', 'rpe', 'logged'])
        s['player_id'] = pid[s.player_id.to_numpy()]; s['date'] = self.dates[s.date.to_numpy()]
        s['session_id'] = 'AG-SYN-S' + s.session_id.astype(str).str.zfill(8); s['srpe'] = s.rpe * s.duration_min; s['is_synthetic'] = True
        logged = s[s.logged].groupby(['player_id', 'date']).agg(load=('srpe', 'sum'), session_count=('srpe', 'size')).reset_index()
        w = w.merge(logged, on=['player_id', 'date'], how='left', validate='one_to_one')
        trained = s.groupby(['player_id', 'date']).size().rename('any').reset_index()
        w = w.merge(trained, on=['player_id', 'date'], how='left')
        w['rest_day_flag'] = w['any'].isna() & w.availability_status.eq('available'); w = w.drop(columns='any')
        ill = pd.DataFrame(ill_rows)
        if len(ill):
            sym = {}
            for r in ill.itertuples():
                for k in range(r.days_ill): sym[(r.player_id, r.illness_onset_date + pd.Timedelta(days=k))] = r.symptoms
            w['illness_symptoms'] = [sym.get(k) if rp else None for k, rp in zip(zip(w.player_id, w.date), w.illness_report_present)]
        else:
            w['illness_symptoms'] = None
        w = w.merge(self.players[['player_id', 'team_id']], on='player_id')
        w['is_warmup'] = w.date < self.dates[self.warmup]
        w['is_synthetic'] = True
        order = ['player_id', 'team_id', 'date', 'is_warmup', 'wellness_report_present', 'readiness', 'fatigue', 'fatigue_burden', 'sleep_quality',
                 'sleep_duration_hours', 'soreness', 'stress', 'mood', 'load', 'session_count', 'rest_day_flag', 'availability_status',
                 'injury_report_present', 'self_reported_injury_location', 'self_reported_injury_severity', 'illness_report_present', 'illness_symptoms', 'is_synthetic']
        self.wellness = w[order].sort_values(['player_id', 'date']).reset_index(drop=True)
        self.sessions = s.drop(columns=[]).sort_values(['player_id', 'date', 'session_id']).reset_index(drop=True)
        self.appearances = pd.DataFrame(app_rows).assign(is_synthetic=True)
        inj = pd.DataFrame(inj_rows, columns=['player_id', 'team_id', 'injury_onset_date', 'injury_body_area', 'self_report_site', 'severity', 'days_missed', 'return_date', 'censored_at_end'])
        if len(inj):
            fx = self.fixtures
            inj['games_missed'] = [int(((fx.team_id == r.team_id) & (fx.match_date >= r.injury_onset_date) & (fx.match_date < r.return_date)).sum()) for r in inj.itertuples()]
        else:
            inj['games_missed'] = []
        inj.insert(0, 'injury_event_id', [f'AG-SYN-I{i + 1:06d}' for i in range(len(inj))])
        self.injuries = inj.drop(columns=['self_report_site']).assign(is_synthetic=True)
        illdf = pd.DataFrame(ill_rows, columns=['player_id', 'team_id', 'illness_onset_date', 'days_ill', 'symptoms', 'censored_at_end'])
        illdf.insert(0, 'illness_event_id', [f'AG-SYN-L{i + 1:06d}' for i in range(len(illdf))])
        self.illness = illdf.assign(is_synthetic=True)
        self.truth = pd.DataFrame(truth_rows)
        self.load_true = pd.DataFrame(load_true, index=self.dates, columns=pid)

    # ------------------------------------------------------------------ export
    def export(self, out_dir, run_meta):
        out = assert_not_source_data(out_dir); internal = out / '_internal'
        internal.mkdir(parents=True, exist_ok=True)
        tables = {'players': self.players, 'teams': self.teams, 'fixtures': self.fixtures, 'appearances': self.appearances,
                  'training_sessions': self.sessions, 'wellness_daily': self.wellness, 'injury_events': self.injuries, 'illness_events': self.illness}
        counts = {}
        for name, df in tables.items():
            df.to_parquet(out / f'{name}.parquet', index=False); counts[name] = len(df)
        self.latent_table.to_parquet(internal / 'latent_players.parquet', index=False)
        self.truth.to_parquet(internal / 'event_truth.parquet', index=False)
        self.load_true.reset_index(names='date').to_parquet(internal / 'true_daily_load.parquet', index=False)
        save_json(out / 'run_manifest.json', dict(run_meta, counts=counts))
        proto = {k: v for k, v in self.cfg['protocol'].items() if k not in ('note', 'development_team_share')}
        teams = sorted(self.teams.team_id)
        k = max(1, int(round(len(teams) * self.cfg['protocol']['development_team_share'])))
        proto.update(development_teams=teams[:k], external_teams=teams[k:], note=self.cfg['protocol']['note'],
                     dataset_label=f"Synthetic season {self.cfg['timeline']['season_label']}")
        save_json(out / 'dataset_protocol.json', proto)
        return counts


def round_robin(n):
    """Circle-method rounds of (home, away) index pairs; None marks a bye/external opponent."""
    ids = list(range(n)) + ([None] if n % 2 else [])
    m, rounds = len(ids), []
    for _ in range(m - 1):
        rounds.append([(ids[i], ids[m - 1 - i]) for i in range(m // 2)])
        ids = [ids[0], ids[-1]] + ids[1:-1]
    return rounds


def run(profile, scenario='default', seed=None, out_name=None):
    config, params = load_inputs()
    config = apply_scenario(config, scenario)
    seed = config['seed'] if seed is None else seed
    g = Generator(config, params, profile, seed)
    g.build_population(); g.build_fixtures(); g.simulate()
    name = out_name or (profile if scenario == 'default' and seed == config['seed'] else f'{profile}_{scenario}_s{seed}')
    meta = {'generation_version': VERSION, 'profile': profile, 'scenario_id': scenario, 'seed': seed,
            'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'config_sha256': hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
            'fitted_params_sha256': hashlib.sha256((SYNTHETIC / 'fitted_params.json').read_bytes()).hexdigest(),
            'timeline': [str(g.dates[0].date()), str(g.dates[-1].date())], 'warmup_days': g.warmup,
            'season_label': config['timeline'].get('season_label'), 'season_start_month': config['timeline']['season_start_month'],
            'winter_breaks': getattr(g, 'break_windows', []), 'source_type': 'synthetic',
            'is_synthetic': True, 'assumptions': config['assumptions']}
    counts = g.export(SYNTHETIC / name, meta)
    return SYNTHETIC / name, counts


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--profile', default='debug'); ap.add_argument('--scenario', default='default')
    ap.add_argument('--seed', type=int); ap.add_argument('--out'); a = ap.parse_args()
    path, counts = run(a.profile, a.scenario, a.seed, a.out)
    print(json.dumps({'written': path.name, 'counts': counts}))


if __name__ == '__main__':
    main()
