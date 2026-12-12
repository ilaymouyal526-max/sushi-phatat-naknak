"""Unattended weekly run: pick the next city + business type from a config file, no questions asked.

Config: $LEAD_AGENT_HOME/rotation.json if it exists, else lead_agent/data/rotation.json.
State:  $LEAD_AGENT_HOME/rotation_state.json (which step is next + a short history).
Output: the normal run files in $LEAD_AGENT_HOME, plus weekly-latest.json and weekly_runs.csv.

The step only advances after a successful run, so a failed week is retried next time.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path
from typing import Callable

from . import paths

DEFAULT_CONFIG = paths.PACKAGE_DATA / "rotation.json"
HISTORY_KEEP = 52


def config_path(explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit)
    user = paths.home() / "rotation.json"
    return user if user.exists() else DEFAULT_CONFIG


def load_config(path: Path) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cats = [c for c in cfg.get("categories", []) if str(c).strip()]
    cities = [c for c in cfg.get("cities", []) if str(c).strip()]
    if not cats or not cities:
        raise ValueError(f"{path}: needs non-empty 'categories' and 'cities' lists")
    return {"categories": cats, "cities": cities, "limit": int(cfg.get("limit", 60))}


def state_path() -> Path:
    return paths.home() / "rotation_state.json"


def load_state() -> dict:
    p = state_path()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("step", 0)
                data.setdefault("history", [])
                return data
        except ValueError:
            pass
    return {"step": 0, "history": []}


def save_state(state: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def pick(cfg: dict, step: int) -> tuple[str, str]:
    """Step -> (city, category). Types rotate every step; the city moves on after a full round of types."""
    cats, cities = cfg["categories"], cfg["cities"]
    category = cats[step % len(cats)]
    city = cities[(step // len(cats)) % len(cities)]
    return city, category


def _find_args(city: str, category: str, limit: int) -> argparse.Namespace:
    return argparse.Namespace(city=city, bbox=None, category=category, limit=limit, include_seen=False,
                              no_audit=False, out_dir=None, show=10)


def _append_log(row: dict) -> None:
    p = paths.home() / "weekly_runs.csv"
    fields = ["date", "step", "city", "category", "delivered", "hot", "warm", "html", "xlsx"]
    new = not p.exists()
    with p.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


def run(find: Callable[[argparse.Namespace], dict], dry_run: bool = False, config: str | None = None) -> dict:
    cfg = load_config(config_path(config))
    state = load_state()
    step = int(state["step"])
    city, category = pick(cfg, step)
    nxt_city, nxt_cat = pick(cfg, step + 1)
    if dry_run:
        return {"dry_run": True, "step": step, "city": city, "category": category, "limit": cfg["limit"],
                "after_that": {"city": nxt_city, "category": nxt_cat}}

    paths.home().mkdir(parents=True, exist_ok=True)
    result = find(_find_args(city, category, cfg["limit"]))
    stats = result.get("stats", {})
    files = result.get("files", {})
    row = {"date": dt.date.today().isoformat(), "step": step, "city": city, "category": category,
           "delivered": stats.get("delivered", 0), "hot": stats.get("hot", 0), "warm": stats.get("warm", 0),
           "html": files.get("html", ""), "xlsx": files.get("xlsx", "")}
    _append_log(row)
    state["step"] = step + 1
    state["history"] = (state["history"] + [row])[-HISTORY_KEEP:]
    save_state(state)
    summary = {**row, "files": files, "stats": stats, "top": result.get("top", []),
               "next": {"city": nxt_city, "category": nxt_cat}}
    (paths.home() / "weekly-latest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
    return summary
