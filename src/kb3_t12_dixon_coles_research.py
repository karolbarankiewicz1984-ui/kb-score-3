"""T12 isolated, unfitted Dixon-Coles low-score overlay of fixed M0 lambdas.

Dixon & Coles (1997), eq. 4.2, DOI 10.1111/1467-9876.00065.
No I/O, labels, fitting, live integration, or eligibility certification.
The predeclared research hypothesis is rho=-0.05, not a fitted coefficient.
"""
from __future__ import annotations

import math
from src.kb3_step13_baseline import (
    BaselineParameters, BaselineSafetyError, _number, _poisson_probs,
)
from src.kb3_step15_goal_markets import LINES, validate_goal_markets

RHO_CHALLENGER = -0.05
NUMERIC_TOL = 2e-12


def joint_score_distribution(home_lambda, away_lambda, *, rho, params=None):
    """Return normalized (home goals, away goals, probability) and retained mass.

    Reject impossible factors rather than clipping or silently changing rho.
    Only the four low-score cells change; both marginal PMFs stay identical.
    """
    p = BaselineParameters() if params is None else params
    if not isinstance(p, BaselineParameters):
        raise BaselineSafetyError("T12_INVALID_PARAMETERS")
    h = _number(home_lambda, name="T12_HOME_LAMBDA", low=1e-6, high=8.0)
    a = _number(away_lambda, name="T12_AWAY_LAMBDA", low=1e-6, high=8.0)
    r = _number(rho, name="T12_RHO", low=max(-1/h, -1/a), high=min(1., 1/(h*a)))
    factors = {(0, 0): 1-h*a*r, (0, 1): 1+h*r,
               (1, 0): 1+a*r, (1, 1): 1-r}
    if any(v < 0 or not math.isfinite(v) for v in factors.values()):
        raise BaselineSafetyError("T12_INVALID_TAU")
    hp, ap = _poisson_probs(h, p), _poisson_probs(a, p)
    for pmf, lam in ((hp, h), (ap, a)):
        while len(pmf) < 4:
            pmf.append(pmf[-1] * lam / len(pmf))
    mh, ma = math.fsum(hp), math.fsum(ap)
    mass = mh*ma
    if mass <= 0 or abs(mass-1) > 2*p.poisson_tail_tolerance + 1e-12:
        raise BaselineSafetyError("T12_UNRESOLVED_TAIL")
    joint = tuple((i, j, x*y*factors.get((i, j), 1.)/mass)
                  for i, x in enumerate(hp) for j, y in enumerate(ap))
    if any(v < 0 or not math.isfinite(v) for _, _, v in joint):
        raise BaselineSafetyError("T12_INVALID_JOINT")
    if abs(math.fsum(v for _, _, v in joint)-1) > NUMERIC_TOL:
        raise BaselineSafetyError("T12_JOINT_MASS_CHANGED")
    for side, pmf, m in ((0, hp, mh), (1, ap, ma)):
        for k, v in enumerate(pmf):
            if abs(math.fsum(row[2] for row in joint if row[side] == k)-v/m) > NUMERIC_TOL:
                raise BaselineSafetyError("T12_MARGINAL_CHANGED")
    return joint, mass


def markets_from_lambdas(home_lambda, away_lambda, *, rho=RHO_CHALLENGER, params=None):
    """All markets from the corrected common 90-minute joint PMF, no model fit."""
    joint, mass = joint_score_distribution(home_lambda, away_lambda, rho=rho, params=params)
    p1x2 = {
        "1": math.fsum(v for i, j, v in joint if i > j),
        "X": math.fsum(v for i, j, v in joint if i == j),
        "2": math.fsum(v for i, j, v in joint if i < j),
    }
    over = {line: math.fsum(v for i, j, v in joint if i+j > int(float(line)))
            for line in LINES}
    under = {line: math.fsum(v for i, j, v in joint if i+j <= int(float(line)))
             for line in LINES}
    btts = {
        "yes": math.fsum(v for i, j, v in joint if i and j),
        "no": math.fsum(v for i, j, v in joint if not i or not j),
    }
    team_goals = {
        side: {
            "exact": {str(k): math.fsum(row[2] for row in joint if row[idx] == k)
                      for k in range(4)},
            "at_least": {f"{k}+": math.fsum(row[2] for row in joint if row[idx] >= k)
                         for k in (1, 2, 3)},
        } for idx, side in ((0, "home"), (1, "away"))
    }
    result = {
        "schema": "kb3-t12-dc-goal-markets-research-v1",
        "model_family": "M0_FIXED_LAMBDAS_DIXON_COLES_OVERLAY_RESEARCH",
        "status": "UNFITTED_RESEARCH_ONLY_NOT_PRODUCTION",
        "rho": float(rho),
        "match_duration": "REGULAR_90_MINUTES",
        "expected_goals": {"home": float(home_lambda), "away": float(away_lambda)},
        "p_1x2": p1x2, "p_over": over, "p_under": under,
        "p_btts": btts, "team_goals": team_goals,
        "top_5_scorelines": [
            {"home": i, "away": j, "probability": v}
            for i, j, v in sorted(joint, key=lambda row: (-row[2], row[0], row[1]))[:5]
        ],
        "retained_joint_mass_before_normalization": mass,
        "research_only": True, "production_approved": False,
        "trained_or_calibrated_here": False, "training_allowed": False,
    }
    validate_goal_markets(result)
    return result
