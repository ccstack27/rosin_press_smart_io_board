#!/usr/bin/env python3
"""
track_time.py - Per-project time tracker (Mils & Copper Co.).

A light, flexible, CLI-only time tracker. Pure hours - no rates or money.

Design
------
* **Store (source of truth):** one flat, normalized CSV - `entries.csv` - with one
  row per entry and a stable `id`. Columns:
      id,date,who,start,end,hours,source,task
  It is easy to parse, append to, edit by id, and dedup on import. It lives under
  client_private/time/ (git-ignored), so it never reaches the shared repo.
* **Views:** the pretty timesheet (identity block + entries + accumulated hours +
  task summary), in Markdown / CSV / PDF, is *generated on demand* from the store.
  The store is data; the timesheet is a rendered report.

Three ways to get time in
-------------------------
1. Live login / logout   - clock in/out; the system clock timestamps it.
2. Inbox import          - drop a Clockify (or own-format) CSV/PDF in inbox/ and
                           `import` it (dedups; preview first, then --commit).
3. Manual add / edit     - add / edit / rm entries by CLI flags and id.

Usage
-----
    py scripts/track_time.py init
    py scripts/track_time.py login
    py scripts/track_time.py logout --task "Review + squash-merge PR"
    py scripts/track_time.py add --who JF --date 2026-07-13 --hours 3.5 --task "Routing"
    py scripts/track_time.py add --who JF --date 2026-07-13 --start 13:00 --end 16:30 --task "Routing"
    py scripts/track_time.py list
    py scripts/track_time.py edit 7f3a2c --hours 4
    py scripts/track_time.py rm 7f3a2c
    py scripts/track_time.py import                 # preview inbox/
    py scripts/track_time.py import --who JF --commit
    py scripts/track_time.py generate --from 2026-07-07 --to 2026-07-13 --format pdf
    py scripts/track_time.py status

CSV import & Markdown/CSV output use the standard library only.
PDF import needs `pdfplumber`; PDF output needs `reportlab` (both optional).
"""

from __future__ import annotations

import argparse
import csv
import re
import secrets
import sys
from datetime import date, datetime
from pathlib import Path

# Unicode-safe stdout on Windows terminals.
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

# --------------------------------------------------------------------------- #
# Layout - everything lives under the git-ignored private folder.
# --------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parent.parent          # scripts/ -> project root
TIME_DIR = REPO_ROOT / "client_private" / "time"
STORE_FILE = TIME_DIR / "entries.csv"                       # flat source of truth
CONFIG_FILE = TIME_DIR / "config.json"
INBOX_DIR = TIME_DIR / "inbox"
PROCESSED_DIR = INBOX_DIR / "processed"

FIELDNAMES = ["id", "date", "who", "start", "end", "hours", "source", "task"]

DEFAULT_CONFIG = {
    "codename": "project-codename",
    "owner": "Carlo",
    "identity": {
        "Name": "Carlo Cabase",
        "Role": "Engineering",
        "Company": "Mils & Copper Co.",
        "Supervisor": "",
    },
    # who -> role label (used only for grouping in views; no rates)
    "people": {"Carlo": "lead"},
    # Client-facing invoice defaults (used by the `bill` / `invoice` command).
    "billing": {
        "rate_usd_per_hr": 30.0,
        "currency": "USD",
        "client_name": "",
        "client_address": "",
        "job_description": "Hardware Development",
        "job_details_note": "Hardware development services rendered during the period covered: ",
        "sender_name": "Carlo Jhon J. Cabase, REE",
        "sender_title": "INDEPENDENT CONTRACTOR & CONSULTANT",
        "sender_address": "Abado Compound, Ilang,\nDavao City, 8000, Philippines",
        "sender_email": "cjcabase@gmail.com",
        "sender_phone": "+639562113022",
        "wise_link": "wise.com/pay/me/carlojhonc",
        "wise_qr_path": "wise_qr.png",
        "paypal_link": "paypal.me/carlojhonc",
        "paypal_qr_path": "paypal_qr.jpeg",
        "thank_you_message": "I truly appreciate your support and value your trust in us.",
        "invoice_prefix": "CJC",
        "invoice_registry": {},
    },
}

# --------------------------------------------------------------------------- #
# Terminal colors (enable ANSI on Windows, same approach as loop.py).
# --------------------------------------------------------------------------- #

COLOR_RESET = "\033[0m"
COLOR_BOLD = "\033[1m"
COLOR_RED = "\033[31m"
COLOR_GREEN = "\033[32m"
COLOR_YELLOW = "\033[33m"
COLOR_CYAN = "\033[36m"
COLOR_GRAY = "\033[90m"


def _enable_color() -> None:
    global COLOR_RESET, COLOR_BOLD, COLOR_RED, COLOR_GREEN, COLOR_YELLOW, COLOR_CYAN, COLOR_GRAY
    try:
        if sys.platform == "win32":
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)  # VT processing
    except Exception:
        COLOR_RESET = COLOR_BOLD = COLOR_RED = COLOR_GREEN = ""
        COLOR_YELLOW = COLOR_CYAN = COLOR_GRAY = ""


_enable_color()


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def die(msg: str) -> None:
    sys.exit(f"{COLOR_RED}ERROR: {msg}{COLOR_RESET}")


def info(msg: str) -> None:
    print(f"{COLOR_GREEN}{msg}{COLOR_RESET}")


def warn(msg: str) -> None:
    print(f"{COLOR_YELLOW}{msg}{COLOR_RESET}")


def today_iso() -> str:
    return date.today().isoformat()


def now_hm() -> str:
    return datetime.now().strftime("%H:%M")


TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def parse_iso_date(value: str) -> str:
    """Validate/normalize a date to ISO YYYY-MM-DD, accepting a few common forms."""
    v = value.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            continue
    die(f"bad date '{value}' - use YYYY-MM-DD.")


def norm_time(value: str) -> str:
    """Normalize a clock time to zero-padded HH:MM."""
    v = value.strip()
    m = TIME_RE.match(v)
    if not m:
        die(f"bad time '{value}' - use HH:MM (24-hour).")
    h, mm = int(m.group(1)), int(m.group(2))
    if not (0 <= h < 24 and 0 <= mm < 60):
        die(f"time out of range '{value}'.")
    return f"{h:02d}:{mm:02d}"


def shift_hours(start: str, end: str) -> float:
    """Hours between HH:MM start and end; rolls over midnight if end <= start."""
    sh, sm = (int(x) for x in start.split(":"))
    eh, em = (int(x) for x in end.split(":"))
    mins = (eh * 60 + em) - (sh * 60 + sm)
    if mins <= 0:
        mins += 24 * 60
    return round(mins / 60, 2)


def parse_hours(value) -> float:
    try:
        h = float(value)
    except (TypeError, ValueError):
        die(f"bad hours '{value}' - use a number like 2.5.")
    if h <= 0:
        die(f"hours must be positive (got {h}).")
    return round(h, 2)


def fmt_hours(h: float) -> str:
    return f"{h:g}"


def fingerprint(who: str, day: str, start: str, end: str, task: str) -> str:
    import hashlib

    raw = "|".join(x.strip().lower() for x in (who, day, start, end, task))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# Config + store I/O
# --------------------------------------------------------------------------- #

def load_config() -> dict:
    import json

    if not CONFIG_FILE.exists():
        die("not initialized. Run `py scripts/track_time.py init` first.")
    try:
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        die(f"could not read {CONFIG_FILE}: {e}")
    cfg.setdefault("owner", "Carlo")
    cfg.setdefault("identity", {})
    cfg.setdefault("people", {})
    cfg.setdefault("codename", REPO_ROOT.name)
    # Billing block: seed missing keys so older configs still work.
    billing = cfg.setdefault("billing", {})
    for k, v in DEFAULT_CONFIG["billing"].items():
        billing.setdefault(k, v)
    return cfg


def role_of(cfg: dict, who: str) -> str:
    for name, role in cfg.get("people", {}).items():
        if name.lower() == who.lower():
            return role
    return ""


def canonical_who(cfg: dict, who: str) -> str:
    """Return the config's spelling of `who` if known, else the given value."""
    for name in cfg.get("people", {}):
        if name.lower() == who.lower():
            return name
    return who


def load_entries() -> list[dict]:
    if not STORE_FILE.exists():
        return []
    with STORE_FILE.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in FIELDNAMES:
            r.setdefault(k, "")
    return rows


def save_entries(rows: list[dict]) -> None:
    rows = sorted(rows, key=lambda r: (r.get("date", ""), r.get("start", ""), r.get("who", "")))
    STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with STORE_FILE.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDNAMES)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDNAMES})


def new_id(existing: set[str]) -> str:
    while True:
        candidate = secrets.token_hex(3)  # 6 hex chars
        if candidate not in existing:
            return candidate


def find_entry(rows: list[dict], entry_id: str) -> dict | None:
    matches = [r for r in rows if r["id"] == entry_id]
    if matches:
        return matches[0]
    # allow unique prefix match for convenience
    pref = [r for r in rows if r["id"].startswith(entry_id)]
    return pref[0] if len(pref) == 1 else None


def make_entry(cfg: dict, existing_ids: set[str], *, who: str, day: str,
               start: str, end: str, hours: float | None, source: str, task: str) -> dict:
    who = canonical_who(cfg, who)
    if start and end and hours is None:
        hours = shift_hours(start, end)
    return {
        "id": new_id(existing_ids),
        "date": day,
        "who": who,
        "start": start,
        "end": end,
        "hours": fmt_hours(hours) if hours is not None else "",
        "source": source,
        "task": " ".join(task.split()),
    }


# --------------------------------------------------------------------------- #
# Display helpers (store dates are ISO; views convert to the Zuyzo formats)
# --------------------------------------------------------------------------- #

def disp_date(iso: str) -> str:
    """ISO YYYY-MM-DD -> 'MM/DD/YY Ddd' (Zuyzo entry-row format)."""
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%m/%d/%y %a")
    except ValueError:
        return iso


def short_date(iso: str) -> str:
    """ISO -> 'M/D/YY' non-padded (Zuyzo 'Weeks of' format)."""
    try:
        d = datetime.strptime(iso, "%Y-%m-%d").date()
    except ValueError:
        return iso
    return f"{d.month}/{d.day}/{d.strftime('%y')}"


def eval_date(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%d")
    except ValueError:
        return iso
    return f"{d.month}/{d.day}/{d.strftime('%y')} {d.strftime('%a')}"


def disp_shift(start: str, end: str) -> str:
    return f"{start}-{end}" if (start and end) else ""


def to_12h(shift: str) -> str:
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$", shift)
    if not m:
        return shift

    def fmt(h: str, mm: str) -> str:
        hi = int(h)
        return f"{hi % 12 or 12}:{mm}{'AM' if hi < 12 else 'PM'}"

    return f"{fmt(m.group(1), m.group(2))}-{fmt(m.group(3), m.group(4))}"


def in_range(day: str, start: str | None, end: str | None) -> bool:
    if start and day < start:
        return False
    if end and day > end:
        return False
    return True


def filtered(rows: list[dict], start: str | None, end: str | None,
             who: str | None) -> list[dict]:
    out = [r for r in rows if in_range(r["date"], start, end)]
    if who:
        out = [r for r in out if r["who"].lower() == who.lower()]
    return sorted(out, key=lambda r: (r["date"], r.get("start", "")))


# --------------------------------------------------------------------------- #
# Commands: setup
# --------------------------------------------------------------------------- #

def cmd_init(args: argparse.Namespace) -> None:
    import json

    TIME_DIR.mkdir(parents=True, exist_ok=True)
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    created = []
    if not CONFIG_FILE.exists():
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
        cfg["codename"] = REPO_ROOT.name
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        created.append(CONFIG_FILE)
    if not STORE_FILE.exists():
        save_entries([])
        created.append(STORE_FILE)

    print(f"{COLOR_GREEN}{COLOR_BOLD}Time tracker ready under{COLOR_RESET} "
          f"{COLOR_YELLOW}{TIME_DIR}{COLOR_RESET} {COLOR_GRAY}(git-ignored){COLOR_RESET}")
    for p in created:
        print(f"  + {p.relative_to(REPO_ROOT)}")
    if not created:
        print(f"  {COLOR_GRAY}(already initialized){COLOR_RESET}")
    print(f"\nEdit identity/people in {COLOR_YELLOW}{CONFIG_FILE.relative_to(REPO_ROOT)}{COLOR_RESET}, "
          f"then `login`/`logout`, `add`, or drop files in "
          f"{COLOR_YELLOW}{INBOX_DIR.relative_to(REPO_ROOT)}{COLOR_RESET} and `import`.")


# --------------------------------------------------------------------------- #
# Commands: live login / logout
# --------------------------------------------------------------------------- #

def _open_entry_for(rows: list[dict], who: str, day: str) -> dict | None:
    for r in rows:
        if r["who"].lower() == who.lower() and r["date"] == day and not r["end"]:
            return r
    return None


def cmd_login(args: argparse.Namespace) -> None:
    cfg = load_config()
    who = canonical_who(cfg, args.who or cfg["owner"])
    rows = load_entries()
    day = today_iso()
    at = norm_time(args.at) if args.at else now_hm()

    existing_open = _open_entry_for(rows, who, day)
    if existing_open:
        warn(f"{who} is already logged in at {existing_open['start']} today "
             f"(entry {existing_open['id']}). Did you mean `logout`?")
        return

    entry = make_entry(cfg, {r["id"] for r in rows}, who=who, day=day,
                       start=at, end="", hours=None, source="login", task="")
    rows.append(entry)
    save_entries(rows)
    info(f"Logged in {who} at {at} on {disp_date(day)}  [{entry['id']}]")


def cmd_logout(args: argparse.Namespace) -> None:
    cfg = load_config()
    who = canonical_who(cfg, args.who or cfg["owner"])
    rows = load_entries()
    day = today_iso()
    at = norm_time(args.at) if args.at else now_hm()

    entry = _open_entry_for(rows, who, day)
    if not entry:
        warn(f"No open session for {who} today - `login` first?")
        return

    task = args.task
    if task is None:
        try:
            task = input(f"{COLOR_CYAN}What was {who}'s task? {COLOR_RESET}").strip()
        except EOFError:
            task = ""
    entry["end"] = at
    entry["hours"] = fmt_hours(shift_hours(entry["start"], at))
    if task:
        entry["task"] = " ".join(task.split())
    save_entries(rows)
    info(f"Logged out {who} at {at}. Session {entry['hours']}h.  [{entry['id']}]")


# --------------------------------------------------------------------------- #
# Commands: manual add / edit / rm / list
# --------------------------------------------------------------------------- #

def cmd_add(args: argparse.Namespace) -> None:
    cfg = load_config()
    rows = load_entries()
    who = args.who or cfg["owner"]
    day = parse_iso_date(args.date) if args.date else today_iso()
    task = (args.task or "").strip()

    start = norm_time(args.start) if args.start else ""
    end = norm_time(args.end) if args.end else ""
    hours: float | None
    if args.hours is not None:
        hours = parse_hours(args.hours)
    elif start and end:
        hours = shift_hours(start, end)
    else:
        die("provide --hours, or both --start and --end.")

    entry = make_entry(cfg, {r["id"] for r in rows}, who=who, day=day, start=start,
                       end=end, hours=hours, source="manual", task=task)
    rows.append(entry)
    save_entries(rows)
    info(f"Added {entry['hours']}h for {entry['who']} on {disp_date(day)}  [{entry['id']}]"
         + (f" - {task}" if task else ""))


def cmd_edit(args: argparse.Namespace) -> None:
    cfg = load_config()
    rows = load_entries()
    entry = find_entry(rows, args.id)
    if not entry:
        die(f"no entry matching id '{args.id}'.")

    if args.who is not None:
        entry["who"] = canonical_who(cfg, args.who)
    if args.date is not None:
        entry["date"] = parse_iso_date(args.date)
    if args.start is not None:
        entry["start"] = norm_time(args.start) if args.start else ""
    if args.end is not None:
        entry["end"] = norm_time(args.end) if args.end else ""
    if args.task is not None:
        entry["task"] = " ".join(args.task.split())
    if args.hours is not None:
        entry["hours"] = fmt_hours(parse_hours(args.hours))
    elif args.start is not None or args.end is not None:
        # recompute from the (possibly updated) shift when both ends are known
        if entry["start"] and entry["end"]:
            entry["hours"] = fmt_hours(shift_hours(entry["start"], entry["end"]))

    save_entries(rows)
    info(f"Updated {entry['id']}: {disp_date(entry['date'])} {entry['who']} "
         f"{disp_shift(entry['start'], entry['end']) or entry['hours'] + 'h'} - {entry['task']}")


def cmd_rm(args: argparse.Namespace) -> None:
    rows = load_entries()
    entry = find_entry(rows, args.id)
    if not entry:
        die(f"no entry matching id '{args.id}'.")
    rows = [r for r in rows if r["id"] != entry["id"]]
    save_entries(rows)
    info(f"Removed {entry['id']} ({disp_date(entry['date'])} {entry['who']} "
         f"{entry['hours']}h - {entry['task']})")


def _print_table(rows: list[dict]) -> None:
    if not rows:
        print(f"  {COLOR_GRAY}(no entries){COLOR_RESET}")
        return
    print(f"  {COLOR_BOLD}{'id':<7}{'date':<14}{'who':<10}{'shift':<14}{'hrs':>5}  task{COLOR_RESET}")
    for r in rows:
        shift = disp_shift(r["start"], r["end"]) or "-"
        task = r["task"] if len(r["task"]) <= 42 else r["task"][:39] + "..."
        print(f"  {r['id']:<7}{disp_date(r['date']):<14}{r['who']:<10}{shift:<14}"
              f"{r['hours']:>5}  {COLOR_GRAY}{task}{COLOR_RESET}")


def cmd_list(args: argparse.Namespace) -> None:
    load_config()
    start = parse_iso_date(args.start) if args.start else None
    end = parse_iso_date(args.end) if args.end else None
    rows = filtered(load_entries(), start, end, args.who)
    _print_table(rows)
    total = round(sum(float(r["hours"] or 0) for r in rows), 2)
    print(f"  {'-' * 60}\n  {len(rows)} entr{'y' if len(rows) == 1 else 'ies'}, "
          f"{COLOR_YELLOW}{fmt_hours(total)}h{COLOR_RESET} total")


def cmd_status(args: argparse.Namespace) -> None:
    cfg = load_config()
    rows = load_entries()
    print(f"\n{COLOR_BOLD}=================================================={COLOR_RESET}")
    print(f"{COLOR_BOLD}Time tracker - {cfg.get('codename', REPO_ROOT.name)}{COLOR_RESET}")
    print(f"{COLOR_BOLD}=================================================={COLOR_RESET}")
    if not rows:
        print(f"  {COLOR_GRAY}No entries yet. `login`, `add`, or `import`.{COLOR_RESET}")
        print(f"{COLOR_BOLD}=================================================={COLOR_RESET}\n")
        return

    days = sorted(r["date"] for r in rows)
    print(f"  {COLOR_GRAY}{days[0]} .. {days[-1]}  ({len(rows)} entries){COLOR_RESET}")
    by_who: dict[str, float] = {}
    for r in rows:
        by_who[r["who"]] = by_who.get(r["who"], 0.0) + float(r["hours"] or 0)
    for who in sorted(by_who):
        role = role_of(cfg, who)
        label = f"{who} ({role})" if role else who
        print(f"  {COLOR_BOLD}{label:<18}{COLOR_RESET} "
              f"{COLOR_YELLOW}{fmt_hours(round(by_who[who], 2))}h{COLOR_RESET}")
    total = round(sum(by_who.values()), 2)
    print(f"  {'-' * 30}\n  Total: {COLOR_YELLOW}{COLOR_BOLD}{fmt_hours(total)}h{COLOR_RESET}")

    open_rows = [r for r in rows if not r["end"] and r["start"]]
    if open_rows:
        print(f"\n  {COLOR_CYAN}Open sessions:{COLOR_RESET}")
        for r in open_rows:
            print(f"    {r['who']} since {r['start']} on {disp_date(r['date'])}  [{r['id']}]")
    print(f"{COLOR_BOLD}=================================================={COLOR_RESET}\n")


# --------------------------------------------------------------------------- #
# Commands: inbox import
#
# We are NOT tied to any one tool (e.g. Clockify). A subcontractor may submit a
# PDF (or CSV) in any layout, as long as each entry carries the three required
# fields: DATE, TASK, and SHIFT (start time - end time). Hours are derived from
# the shift. Recognizers below are deliberately format-tolerant; `import` always
# previews what it parsed so you can eyeball it before --commit.
# --------------------------------------------------------------------------- #

# Time: H:MM / H.MM / HHMM, optional am/pm. Two of them + a separator = a shift.
_AMPM = r"(a\.?m\.?|p\.?m\.?)"
_TIME = r"(\d{1,2})[:.]?(\d{2})\s*" + _AMPM + r"?"
_SHIFT_RE = re.compile(_TIME + r"\s*(?:-|–|—|to|until|thru)\s*" + _TIME, re.I)
_ONE_TIME = re.compile(_TIME, re.I)

# Date: ISO, M/D/YY, or month-name (Jul 13, 2026 / 13 Jul 2026).
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DATE_RES = [
    re.compile(r"\d{4}-\d{1,2}-\d{1,2}"),
    re.compile(r"\d{1,2}/\d{1,2}/\d{2,4}"),
    re.compile(_MONTH + r"\s+\d{1,2},?\s+\d{2,4}", re.I),
    re.compile(r"\d{1,2}\s+" + _MONTH + r",?\s+\d{2,4}", re.I),
]
_WEEKDAY = re.compile(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b", re.I)


def _lc_map(fieldnames) -> dict[str, str]:
    return {(c or "").lower().strip(): c for c in (fieldnames or [])}


def _to24(h, m, ap) -> str | None:
    """Build a validated 24-hour HH:MM, or None if out of range."""
    h, m = int(h), int(m)
    if ap:
        h = h % 12 + (12 if ap.replace(".", "").lower() == "pm" else 0)
    if not (0 <= h < 24 and 0 <= m < 60):
        return None
    return f"{h:02d}:{m:02d}"


def _parse_shift(text: str):
    """Find a start-end time range in `text`. Returns (start24, end24, matched) or None."""
    m = _SHIFT_RE.search(text or "")
    if not m:
        return None
    start = _to24(m.group(1), m.group(2), m.group(3))
    end = _to24(m.group(4), m.group(5), m.group(6))
    if not start or not end:
        return None
    return start, end, m.group(0)


def _parse_one_time(cell: str) -> str:
    """Extract a single HH:MM (24h) from a cell like '09:00:00' or '9:00 AM'."""
    m = _ONE_TIME.search(cell or "")
    return (_to24(m.group(1), m.group(2), m.group(3)) or "") if m else ""


def _find_date(text: str):
    """Find and normalize the first date in `text`. Returns (matched, iso) or None."""
    for rx in _DATE_RES:
        m = rx.search(text or "")
        if m:
            iso = parse_iso_date_soft(m.group(0))
            if iso:
                return m.group(0), iso
    return None


def _parse_csv_file(path: Path) -> list[dict]:
    """Header-flexible CSV parse. Recognizes date / task / shift (or start+end,
    or a duration/hours column) by fuzzy column name - not tied to any one tool."""
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        cols = _lc_map(reader.fieldnames)
        used: set[str] = set()

        def find(*names):
            for n in names:  # exact header first
                if n in cols and cols[n] not in used:
                    used.add(cols[n]); return cols[n]
            for n in names:  # then substring
                for lc, orig in cols.items():
                    if n in lc and orig not in used:
                        used.add(orig); return orig
            return None

        c_date = find("date")
        c_task = find("task", "description", "activity", "notes", "details", "remarks", "work")
        c_shift = find("shift", "time range", "time")
        c_start = find("start time", "time in", "start", "in")
        c_end = find("end time", "time out", "end", "out")
        c_dur = find("duration (decimal)", "duration", "hours", "hrs", "total")
        c_user = find("user", "who", "name", "person")

        out = []
        for raw in reader:
            d = (raw.get(c_date) or "").strip() if c_date else ""
            if not d:
                continue
            start = end = ""
            if c_shift and raw.get(c_shift):
                ps = _parse_shift(raw[c_shift])
                if ps:
                    start, end, _ = ps
            if not start and c_start:
                start = (raw.get(c_start) or "").strip()
            if not end and c_end:
                end = (raw.get(c_end) or "").strip()
            out.append({
                "date": d, "start": start, "end": end,
                "hours": (raw.get(c_dur) or "").strip() if c_dur else "",
                "task": (raw.get(c_task) or "").strip() if c_task else "",
                "who": (raw.get(c_user) or "").strip() if c_user else "",
            })
        return out


def _row_from_text(text: str) -> dict | None:
    """Pull one entry from a text blob (a table row or a line). Requires a DATE
    and a SHIFT - lines with only one (headers, totals, 'Weeks of ...') are skipped."""
    dm = _find_date(text)
    if not dm:
        return None
    ps = _parse_shift(text)
    if not ps:
        return None
    date_tok, iso = dm
    start, end, shift_tok = ps
    task = text.replace(date_tok, " ").replace(shift_tok, " ")
    task = _WEEKDAY.sub(" ", task).replace("|", " ")   # drop weekday cell + table borders
    task = re.sub(r"\s{2,}", " ", task).strip(" -–—|")
    return {"date": iso, "start": start, "end": end, "hours": "",
            "task": task, "who": ""}


def _parse_pdf_file(path: Path) -> list[dict]:
    """Best-effort extraction from a timesheet PDF in any layout.

    Tries pdfplumber tables first, then falls back to scanning text lines. Each
    row/line that has BOTH a date and a shift becomes an entry (date/task/shift are
    the required fields); the leftover text is the task. Layouts vary a lot - always
    review the default dry-run preview before committing.
    """
    try:
        import pdfplumber
    except ImportError:
        die("PDF import needs pdfplumber. Install it: py -m pip install pdfplumber "
            "(or submit the timesheet as CSV instead).")

    out: list[dict] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                for row in table:
                    entry = _row_from_text(" ".join((c or "").strip() for c in row))
                    if entry:
                        out.append(entry)
            if not out:  # no usable tables: scan text lines
                for line in (page.extract_text() or "").splitlines():
                    entry = _row_from_text(line)
                    if entry:
                        out.append(entry)
    return out


def _normalize_raw(cfg: dict, raw: dict, who_override: str | None,
                   source: str) -> dict | None:
    """Turn a parsed raw row into a store entry dict (id filled later)."""
    day = parse_iso_date_soft(raw.get("date", ""))
    if not day:
        return None
    start = _parse_one_time(raw.get("start", ""))
    end = _parse_one_time(raw.get("end", ""))
    hours: float | None = None
    hv = str(raw.get("hours", "")).strip()
    if hv:
        try:
            hours = round(float(hv), 2)
        except ValueError:
            hours = None
    if hours is None and start and end:
        hours = shift_hours(start, end)
    if hours is None:
        return None  # nothing usable
    who = who_override or raw.get("who", "") or cfg["owner"]
    return {
        "id": "",  # filled at commit time; blank in the dry-run preview
        "date": day, "who": canonical_who(cfg, who), "start": start, "end": end,
        "hours": fmt_hours(hours), "source": source, "task": " ".join(raw.get("task", "").split()),
    }


def parse_iso_date_soft(value: str) -> str:
    """Parse a date in many common notations to ISO; returns '' if unrecognized.
    US month/day order is preferred for the ambiguous slash forms (matches the
    house MM/DD/YY convention)."""
    v = (value or "").strip().replace(",", "")
    if not v:
        return ""
    fmts = (
        "%Y-%m-%d", "%Y/%m/%d",
        "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y",
        "%b %d %Y", "%B %d %Y", "%d %b %Y", "%d %B %Y",
        "%b %d %y", "%d %b %y",
    )
    for fmt in fmts:
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _gather_inbox(args_path: str | None) -> list[Path]:
    if args_path:
        p = Path(args_path)
        if not p.is_absolute() and not p.exists():
            p = TIME_DIR / args_path if (TIME_DIR / args_path).exists() else p
        if not p.exists():
            die(f"file not found: {p}")
        return [p]
    if not INBOX_DIR.exists():
        die(f"no inbox at {INBOX_DIR}. Run init.")
    files = [p for p in sorted(INBOX_DIR.iterdir())
             if p.is_file() and p.suffix.lower() in (".csv", ".pdf")]
    if not files:
        die(f"inbox is empty: {INBOX_DIR}")
    return files


def cmd_import(args: argparse.Namespace) -> None:
    cfg = load_config()
    rows = load_entries()
    seen = {fingerprint(r["who"], r["date"], r["start"], r["end"], r["task"]) for r in rows}
    existing_ids = {r["id"] for r in rows}

    files = _gather_inbox(args.path)
    to_add: list[tuple[Path, dict]] = []
    dup = skipped = 0

    for path in files:
        raw_rows = _parse_pdf_file(path) if path.suffix.lower() == ".pdf" else _parse_csv_file(path)
        if not raw_rows:
            warn(f"  {path.name}: no rows recognized (unknown layout?).")
            continue
        file_added = 0
        for raw in raw_rows:
            entry = _normalize_raw(cfg, raw, args.who, source=args.source or path.suffix.lower().lstrip("."))
            if entry is None:
                skipped += 1
                continue
            fp = fingerprint(entry["who"], entry["date"], entry["start"], entry["end"], entry["task"])
            if fp in seen:
                dup += 1
                continue
            seen.add(fp)
            to_add.append((path, entry))
            file_added += 1
        print(f"  {COLOR_BOLD}{path.name}{COLOR_RESET}: {file_added} new "
              f"{COLOR_GRAY}({len(raw_rows)} parsed){COLOR_RESET}")

    if not to_add:
        warn(f"Nothing new to import ({dup} duplicate, {skipped} unusable).")
        return

    # Preview
    print(f"\n{COLOR_BOLD}Preview ({len(to_add)} new entries){COLOR_RESET}"
          f"{'' if args.commit else COLOR_YELLOW + '  [dry run - use --commit to save]' + COLOR_RESET}")
    _print_table([e for _, e in to_add])
    print(f"  {COLOR_GRAY}{dup} duplicate, {skipped} unusable, skipped.{COLOR_RESET}")

    if not args.commit:
        return

    for _, entry in to_add:
        entry["id"] = new_id(existing_ids)
        existing_ids.add(entry["id"])
        rows.append(entry)
    save_entries(rows)

    # Move processed files out of the inbox ("temporary" drop zone).
    if not args.path:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        moved = {p for p, _ in to_add}
        for p in moved:
            dest = PROCESSED_DIR / p.name
            if dest.exists():
                dest = PROCESSED_DIR / f"{p.stem}_{today_iso()}{p.suffix}"
            p.rename(dest)
    info(f"\nImported {len(to_add)} entries. Moved processed file(s) to "
         f"{PROCESSED_DIR.relative_to(REPO_ROOT)}." if not args.path
         else f"\nImported {len(to_add)} entries.")


# --------------------------------------------------------------------------- #
# Commands: generate a timesheet view (md / csv / pdf)
# --------------------------------------------------------------------------- #

def _timesheet_model(cfg: dict, rows: list[dict], start: str | None,
                     end: str | None, summary: str) -> dict:
    total = round(sum(float(r["hours"] or 0) for r in rows), 2)
    days = [r["date"] for r in rows]
    lo, hi = (min(days), max(days)) if days else (start or "", end or "")
    return {
        "identity": cfg.get("identity", {}),
        "codename": cfg.get("codename", REPO_ROOT.name),
        "weeks_of": f"{short_date(lo)}-{short_date(hi)}" if lo and hi else "",
        "eval_date": eval_date(hi) if hi else "",
        "entries": rows,
        "accumulated": fmt_hours(total),
        "summary": summary,
    }


def _render_md(model: dict) -> str:
    idn = model["identity"]
    out = [f"# Time Sheet - {model['codename']}", ""]
    for k in ("Name", "Role", "Company", "Supervisor"):
        if idn.get(k):
            out.append(f"- **{k}:** {idn[k]}")
    if model["weeks_of"]:
        out.append(f"- **Weeks of:** {model['weeks_of']}")
    out += ["", "| Date | Who | Task | Shift | Hours |",
            "|------|-----|------|-------|------:|"]
    for e in model["entries"]:
        shift = disp_shift(e["start"], e["end"]) or "-"
        task = e["task"].replace("|", "\\|")
        out.append(f"| {disp_date(e['date'])} | {e['who']} | {task} | {shift} | {e['hours']} |")
    out += ["", f"- **Accumulated (hours):** {model['accumulated']}"]
    if model["summary"]:
        out.append(f"- **Task Summary:** {model['summary']}")
    if model["eval_date"]:
        out.append(f"- **Evaluation date:** {model['eval_date']}")
    out.append("")
    return "\n".join(out)


def _render_view_csv(model: dict, path: Path) -> None:
    """Write the Zuyzo-style presentational timesheet CSV (identity + table + tail)."""
    idn = model["identity"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Time Sheet", "", ""])
        w.writerow(["", "", ""])
        for k in ("Name", "Role", "Company", "Supervisor"):
            if idn.get(k):
                w.writerow([k, idn[k], ""])
        w.writerow(["Weeks of", model["weeks_of"], ""])
        w.writerow(["", "", ""])
        w.writerow(["Date", "Task", "Shift"])
        for e in model["entries"]:
            w.writerow([disp_date(e["date"]), e["task"], disp_shift(e["start"], e["end"])])
        w.writerow(["", "", ""])
        w.writerow(["Accumulated (hours)", model["accumulated"], ""])
        w.writerow(["Task Summary", model["summary"], ""])
        w.writerow(["Evaluation date", model["eval_date"], ""])


def _wrap_text(text: str, width: int) -> list[str]:
    if not text:
        return [""]
    words, lines, cur = text.split(" "), [], ""
    for wd in words:
        while len(wd) > width:
            if cur:
                lines.append(cur); cur = ""
            lines.append(wd[:width]); wd = wd[width:]
        if not cur:
            cur = wd
        elif len(cur) + 1 + len(wd) <= width:
            cur += " " + wd
        else:
            lines.append(cur); cur = wd
    if cur:
        lines.append(cur)
    return lines or [""]


def _render_pdf(model: dict, path: Path) -> None:
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.units import inch
        from reportlab.pdfgen import canvas
    except ImportError:
        die("PDF output needs reportlab. Install it: py -m pip install reportlab "
            "(or use --format md / csv).")

    def hline(ch, widths):
        return "+" + "+".join(ch * (w + 2) for w in widths) + "+"

    def cell_line(cells, widths):
        return "|" + "|".join(" " + c.ljust(w) + " " for c, w in zip(cells, widths)) + "|"

    def ascii_table(headers, rows, widths):
        out = [hline("-", widths), cell_line(headers, widths), hline("=", widths)]
        for row in rows:
            wrapped = [_wrap_text(c, w) for c, w in zip(row, widths)]
            for i in range(max(len(x) for x in wrapped)):
                out.append(cell_line([w[i] if i < len(w) else "" for w in wrapped], widths))
        out.append(hline("-", widths))
        return out

    idn = model["identity"]
    c = canvas.Canvas(str(path), pagesize=letter)
    W, H = letter
    ml, mt, lh = 0.6 * inch, 0.6 * inch, 14
    c.setFont("Courier-Bold", 20)
    c.drawCentredString(W / 2, H - mt, "TIME SHEET")
    y = H - mt - 0.45 * inch
    value_x = ml + 1.6 * inch
    for k in ("Name", "Role", "Company", "Supervisor", "Weeks of"):
        v = idn.get(k) if k != "Weeks of" else model["weeks_of"]
        if not v:
            continue
        c.setFont("Courier-Bold", 10); c.drawString(ml, y, k)
        c.setFont("Courier", 10); c.drawString(value_x, y, v)
        y -= lh
    y -= 0.15 * inch

    headers, widths = ["Date", "Task", "Shift"], [12, 44, 17]
    table_rows = [[disp_date(e["date"]), e["task"], to_12h(disp_shift(e["start"], e["end"]))]
                  for e in model["entries"]]
    for i, line in enumerate(ascii_table(headers, table_rows, widths)):
        c.setFont("Courier-Bold" if i == 1 else "Courier", 9)
        c.drawString(ml, y, line); y -= 11
    y -= 0.15 * inch

    tail_x = ml + 1.9 * inch
    for label, v in (("Accumulated (hours)", model["accumulated"]),
                     ("Task Summary", model["summary"]),
                     ("Evaluation date", model["eval_date"])):
        if not v:
            continue
        c.setFont("Courier-Bold", 10); c.drawString(ml, y, label)
        c.setFont("Courier", 10)
        if label == "Task Summary":
            for j, ln in enumerate(_wrap_text(v, 52)):
                c.drawString(tail_x, y - j * 12, ln)
            y -= 12 * len(_wrap_text(v, 52))
        else:
            c.drawString(tail_x, y, v); y -= lh
        y -= 4
    c.save()


def _write_timesheet(model: dict, fmt: str, tag: str, suffix: str) -> Path:
    """Render one timesheet file in `fmt` (md/csv/pdf) and return the path written."""
    out = TIME_DIR / f"timesheet_{tag}{suffix}.{fmt}"
    if fmt == "md":
        out.write_text(_render_md(model), encoding="utf-8")
    elif fmt == "csv":
        _render_view_csv(model, out)
    else:  # pdf
        _render_pdf(model, out)
    return out


def cmd_generate(args: argparse.Namespace) -> None:
    cfg = load_config()
    start = parse_iso_date(args.start) if args.start else None
    end = parse_iso_date(args.end) if args.end else None
    rows = filtered(load_entries(), start, end, args.who)
    if not rows:
        die("no entries in that range - nothing to generate.")

    model = _timesheet_model(cfg, rows, start, end, (args.summary or "").strip())
    lo = rows[0]["date"]
    hi = rows[-1]["date"]
    tag = hi  # ISO period-end, matches the Zuyzo archive naming
    suffix = f"_{args.who}" if args.who else ""

    formats = ("md", "csv", "pdf") if args.format == "all" else (args.format,)
    for fmt in formats:
        out = _write_timesheet(model, fmt, tag, suffix)
        info(f"Timesheet written: {out.relative_to(REPO_ROOT)}")
    print(f"  {len(rows)} entries, {short_date(lo)}..{short_date(hi)}, "
          f"{COLOR_YELLOW}{model['accumulated']}h{COLOR_RESET} total")


# --------------------------------------------------------------------------- #
# Commands: bill / invoice (client-facing A5 invoice PDF)
#
# Reads the CSV store (NO PDF parsing). One synthesized line item priced at the
# configured USD rate; both PayPal and Wise payment blocks with static QR codes.
# Invoice numbers are assigned per period and persisted in config's billing
# registry, so re-running for the same period is idempotent.
# --------------------------------------------------------------------------- #

def _resolve_asset(path_str: str) -> Path:
    """Resolve a QR image path relative to TIME_DIR when it isn't absolute."""
    p = Path(path_str)
    return p if p.is_absolute() else TIME_DIR / p


def _next_invoice_number(billing: dict, period_key: str) -> tuple[str, bool]:
    """Return (invoice_no, assigned_new) for `period_key`, minting one if needed.

    Reuses the registry entry when the period was already billed; otherwise picks
    max(existing) + 1 (starting at 1) with the configured prefix.
    """
    prefix = billing.get("invoice_prefix", "CJC")
    registry = billing.setdefault("invoice_registry", {})
    if period_key in registry:
        return registry[period_key], False

    numbers: list[int] = []
    rx = re.compile(rf"{re.escape(prefix)}-(\d+)")
    for val in registry.values():
        m = rx.match(str(val))
        if m:
            numbers.append(int(m.group(1)))
    next_num = max(numbers) + 1 if numbers else 1
    invoice_no = f"{prefix}-{next_num:04d}"
    registry[period_key] = invoice_no
    return invoice_no, True


def _persist_config(cfg: dict) -> None:
    import json

    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def _render_invoice(model: dict, path: Path) -> None:
    """Render an A5 slate/navy invoice PDF (reportlab Platypus). Ported from the
    Billing_Generator reference, with both PayPal and Wise payment blocks."""
    try:
        import os

        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A5
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate,
                                        Spacer, Table, TableStyle)
    except ImportError:
        die("PDF invoice needs reportlab. Install it: py -m pip install reportlab.")

    margin = 28
    doc = SimpleDocTemplate(str(path), pagesize=A5, leftMargin=margin,
                            rightMargin=margin, topMargin=margin, bottomMargin=margin)

    styles = getSampleStyleSheet()
    # Palette: Slate & Navy theme with Sky-blue accent.
    primary_color = colors.HexColor("#1E293B")
    navy_color = colors.HexColor("#1E3A8A")
    accent_color = colors.HexColor("#0284C7")
    text_dark = colors.HexColor("#334155")
    text_light = colors.HexColor("#64748B")
    bg_light = colors.HexColor("#F8FAFC")
    bg_dark_box = colors.HexColor("#0F172A")
    border_color = colors.HexColor("#E2E8F0")

    style_normal = ParagraphStyle('NormalCustom', parent=styles['Normal'],
                                  fontName='Helvetica', fontSize=8, leading=10, textColor=text_dark)

    story = []
    col_w_header = [203, 160]

    # SENDER (left) + INVOICE INFO (right)
    sender_address_formatted = model["sender_address"].replace('\n', '<br/>')
    sender_html = (
        f"<font name='Helvetica-Bold' size=11 color='{primary_color.hexval()}'>{model['sender_name']}</font><br/>"
        f"<font color='{text_light.hexval()}' size=7.5>{model['sender_title']}</font><br/>"
        f"<font color='{text_dark.hexval()}' size=8>"
        f"{sender_address_formatted}<br/>"
        f"{model['sender_email']} | {model['sender_phone']}"
        f"</font>"
    )
    p_sender = Paragraph(sender_html, style_normal)

    p_right_info = Paragraph(
        f"<div align='right'>"
        f"<font size=20 color='{navy_color.hexval()}'><b>INVOICE</b></font><br/>"
        f"<spacer length=6/>"
        f"<font size=8 color='{text_dark.hexval()}'>"
        f"<b>Invoice No:</b> {model['invoice_number']}<br/>"
        f"<b>Date:</b> {model['invoice_date']}<br/>"
        f"<b>Period:</b> {model['period_mdy']}"
        f"</font></div>",
        style_normal,
    )

    header_table = Table([[p_sender, p_right_info]], colWidths=col_w_header)
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 10))

    # Accent separator bar.
    sep_table = Table([[""]], colWidths=[363], rowHeights=[2])
    sep_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), accent_color),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(sep_table)
    story.append(Spacer(1, 12))

    # BILL TO
    client_address_formatted = (model["client_address"].replace('\n', '<br/>')
                                if model["client_address"] else "No Address Provided")
    billed_to_html = (
        f"<font color='{text_light.hexval()}' size=7><b>INVOICE TO:</b></font><br/>"
        f"<font size=9.5 color='{primary_color.hexval()}'><b>{model['client_name']}</b></font><br/>"
        f"<font color='{text_dark.hexval()}' size=8>{client_address_formatted}</font>"
    )
    bill_table = Table([[Paragraph(billed_to_html, style_normal)]], colWidths=[363])
    bill_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), bg_light),
        ('BOX', (0, 0), (0, 0), 0.5, border_color),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(bill_table)
    story.append(Spacer(1, 14))

    # ITEMS TABLE (one synthesized row)
    col_w_items = [203, 50, 50, 60]
    hours, rate, amount = model["hours"], model["rate"], model["amount"]
    p_desc = Paragraph(
        f"<b>{model['job_description']}</b><br/>"
        f"<font size=7 color='{text_light.hexval()}'>"
        f"{model['job_details_note']}{model['period_display']}."
        f"</font>",
        style_normal,
    )
    table_data = [
        [Paragraph("<font color='white'><b>Description</b></font>", style_normal),
         Paragraph("<font color='white'><b>Hours</b></font>", style_normal),
         Paragraph("<font color='white'><b>Rate (USD)</b></font>", style_normal),
         Paragraph("<font color='white'><b>Amount</b></font>", style_normal)],
        [p_desc,
         Paragraph(f"{hours:.2f} hrs", style_normal),
         Paragraph(f"${rate:.2f}/hr", style_normal),
         Paragraph(f"<b>${amount:,.2f}</b>", style_normal)],
    ]
    items_table = Table(table_data, colWidths=col_w_items)
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), primary_color),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, 0), 6),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('LEFTPADDING', (0, 0), (-1, 0), 8),
        ('RIGHTPADDING', (0, 0), (-1, 0), 8),
        ('BACKGROUND', (0, 1), (-1, 1), colors.white),
        ('VALIGN', (0, 1), (-1, 1), 'TOP'),
        ('TOPPADDING', (0, 1), (-1, 1), 8),
        ('BOTTOMPADDING', (0, 1), (-1, 1), 8),
        ('LEFTPADDING', (0, 1), (-1, 1), 8),
        ('RIGHTPADDING', (0, 1), (-1, 1), 8),
        ('BOX', (0, 0), (-1, -1), 0.5, border_color),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, border_color),
    ]))
    story.append(items_table)
    story.append(Spacer(1, 16))

    # PAYMENT (both methods) + TOTAL DUE card
    col_w_footer = [213, 150]

    def _qr_image(path_str: str, label: str):
        resolved = _resolve_asset(path_str)
        if not os.path.exists(resolved):
            warn(f"{label} QR not found at {resolved} - omitting it.")
            return ""
        try:
            img = Image(str(resolved), width=72, height=72)
            img.hAlign = 'LEFT'
            return img
        except Exception as e:  # pragma: no cover - malformed image
            warn(f"could not load {label} QR ({resolved}): {e} - omitting it.")
            return ""

    paypal_img = _qr_image(model["paypal_qr_path"], "PayPal")
    wise_img = _qr_image(model["wise_qr_path"], "Wise")

    p_pay_title = Paragraph(
        f"<font size=8 color='{navy_color.hexval()}'><b>PAYMENT DETAILS</b></font><br/>"
        f"<font size=7 color='{text_dark.hexval()}'>Pay via PayPal or Wise using the "
        f"link or QR code below:</font>",
        style_normal,
    )
    p_paypal = Paragraph(
        f"<font size=7.5 color='{text_dark.hexval()}'><b>PayPal</b><br/>"
        f"<font color='{accent_color.hexval()}'><b>{model['paypal_link']}</b></font></font>",
        style_normal,
    )
    p_wise = Paragraph(
        f"<font size=7.5 color='{text_dark.hexval()}'><b>Wise</b><br/>"
        f"<font color='{accent_color.hexval()}'><b>{model['wise_link']}</b></font></font>",
        style_normal,
    )
    pay_data = [
        [p_pay_title, ""],
        [p_paypal, paypal_img],
        [p_wise, wise_img],
    ]
    payment_cell = Table(pay_data, colWidths=[136, 77])
    payment_cell.setStyle(TableStyle([
        ('SPAN', (0, 0), (1, 0)),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))

    p_total_label = Paragraph(
        "<div align='center'><font size=7.5 color='#94A3B8'><b>TOTAL DUE</b></font></div>",
        style_normal,
    )
    p_total_val = Paragraph(
        f"<div align='center'><font size=14 color='white'><b>{model['currency']} ${amount:,.2f}</b></font></div>",
        style_normal,
    )
    total_box_table = Table([[p_total_label], [p_total_val]], colWidths=[150], rowHeights=[18, 22])
    total_box_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), bg_dark_box),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOX', (0, 0), (-1, -1), 1, primary_color),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    p_thank_you = Paragraph(
        f"<spacer length=8/><div align='right'>"
        f"<font size=7 color='{text_light.hexval()}'>{model['thank_you_message']}</font></div>",
        style_normal,
    )

    footer_table = Table([[payment_cell, [total_box_table, p_thank_you]]], colWidths=col_w_footer)
    footer_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(footer_table)

    doc.build(story)


def cmd_bill(args: argparse.Namespace) -> None:
    cfg = load_config()
    billing = cfg["billing"]
    start = parse_iso_date(args.start) if args.start else None
    end = parse_iso_date(args.end) if args.end else None
    rows = filtered(load_entries(), start, end, args.who)
    if not rows:
        die("no entries in that range - nothing to bill.")

    if not billing.get("client_name"):
        warn("billing.client_name is not set in config.json - the invoice will show a blank client.")

    hours = round(sum(float(r["hours"] or 0) for r in rows), 2)
    lo, hi = rows[0]["date"], rows[-1]["date"]
    period_key = f"{lo}_to_{hi}"
    rate = float(args.rate) if args.rate is not None else float(billing.get("rate_usd_per_hr", 30.0))
    amount = round(hours * rate, 2)

    invoice_number, assigned_new = _next_invoice_number(billing, period_key)
    if assigned_new:
        _persist_config(cfg)

    def _disp(iso: str) -> str:
        try:
            return datetime.strptime(iso, "%Y-%m-%d").strftime("%B %d, %Y")
        except ValueError:
            return iso

    def _mdy(iso: str) -> str:
        try:
            return datetime.strptime(iso, "%Y-%m-%d").strftime("%m/%d/%Y")
        except ValueError:
            return iso

    model = {
        "sender_name": billing["sender_name"],
        "sender_title": billing["sender_title"],
        "sender_address": billing["sender_address"],
        "sender_email": billing["sender_email"],
        "sender_phone": billing["sender_phone"],
        "client_name": billing.get("client_name", ""),
        "client_address": billing.get("client_address", ""),
        "invoice_number": invoice_number,
        "invoice_date": datetime.now().strftime("%B %d, %Y"),
        "period_display": f"{_disp(lo)} - {_disp(hi)}",
        "period_mdy": f"{_mdy(lo)} - {_mdy(hi)}",
        "job_description": billing["job_description"],
        "job_details_note": billing["job_details_note"],
        "hours": hours,
        "rate": rate,
        "amount": amount,
        "currency": billing.get("currency", "USD"),
        "wise_link": billing["wise_link"],
        "wise_qr_path": billing["wise_qr_path"],
        "paypal_link": billing["paypal_link"],
        "paypal_qr_path": billing["paypal_qr_path"],
        "thank_you_message": billing["thank_you_message"],
    }

    suffix = f"_{args.who}" if args.who else ""
    out = TIME_DIR / f"invoice_{hi}{suffix}.pdf"
    _render_invoice(model, out)

    info(f"Invoice written: {out.relative_to(REPO_ROOT)}")
    print(f"  {invoice_number}  {short_date(lo)}..{short_date(hi)}  "
          f"{COLOR_YELLOW}{fmt_hours(hours)}h{COLOR_RESET} x ${rate:.2f} = "
          f"{COLOR_YELLOW}{model['currency']} ${amount:,.2f}{COLOR_RESET}")


# --------------------------------------------------------------------------- #
# Commands: archive
#
# After a period's documents have been generated, billed, and SENT, file the
# rendered output files away into a per-period folder under archive/. This MOVES
# output files only - it never touches entries.csv, the config, or the invoice
# registry (the store stays the single source of truth).
# --------------------------------------------------------------------------- #

def _os_path(path: Path) -> str:
    """OS path string safe for long (>260-char) paths on Windows via the
    \\\\?\\ extended-length prefix; a plain string elsewhere."""
    s = str(path)
    if sys.platform == "win32" and not s.startswith("\\\\?\\"):
        s = "\\\\?\\" + str(path.resolve())
    return s


def cmd_archive(args: argparse.Namespace) -> None:
    load_config()
    start = parse_iso_date(args.start) if args.start else None
    end = parse_iso_date(args.end) if args.end else None
    rows = filtered(load_entries(), start, end, args.who)
    if not rows:
        die("no entries in that range - nothing to archive.")

    lo = rows[0]["date"]
    hi = rows[-1]["date"]
    suffix = f"_{args.who}" if args.who else ""

    folder = f"{short_date(lo).replace('/', '-')}-to-{short_date(hi).replace('/', '-')}"
    dest_dir = TIME_DIR / "archive" / folder
    dest_dir.mkdir(parents=True, exist_ok=True)

    # The 3 rendered outputs the user sends, plus the .md if it happens to exist.
    core_names = [
        f"timesheet_{hi}{suffix}.csv",
        f"timesheet_{hi}{suffix}.pdf",
        f"invoice_{hi}{suffix}.pdf",
    ]
    optional_names = [f"timesheet_{hi}{suffix}.md"]

    moved: list[str] = []
    core_found = 0
    for name in core_names + optional_names:
        src = TIME_DIR / name
        if not src.exists():
            if name in core_names:
                warn(f"  {name}: not found in {TIME_DIR.relative_to(REPO_ROOT)} - skipping.")
            continue
        if name in core_names:
            core_found += 1
        dest = dest_dir / name
        # os.replace overwrites any prior archived copy atomically; both paths are
        # under TIME_DIR so it is always a same-filesystem move.
        import os

        os.replace(_os_path(src), _os_path(dest))
        moved.append(name)

    if core_found == 0:
        die("none of the period's output files were found - run `generate` / `bill` first.")

    info(f"\nArchived {len(moved)} file(s) to {dest_dir.relative_to(REPO_ROOT)}:")
    for name in moved:
        print(f"  + {name}")


# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Per-project time tracker (Mils & Copper Co.).")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Scaffold client_private/time/ (config, store, inbox).")

    pin = sub.add_parser("login", aliases=["in"], help="Clock in (system clock).")
    pin.add_argument("--who", help="Person (default: config owner).")
    pin.add_argument("--at", help="Override time HH:MM (default: now).")

    pout = sub.add_parser("logout", aliases=["out"], help="Clock out + record the task.")
    pout.add_argument("--who", help="Person (default: config owner).")
    pout.add_argument("--at", help="Override time HH:MM (default: now).")
    pout.add_argument("--task", help="Task text (else you are prompted).")

    pa = sub.add_parser("add", help="Add an entry manually.")
    pa.add_argument("--who", help="Person (default: config owner).")
    pa.add_argument("--date", help="YYYY-MM-DD (default: today).")
    pa.add_argument("--hours", help="Hours, e.g. 2.5 (or give --start/--end).")
    pa.add_argument("--start", help="Shift start HH:MM.")
    pa.add_argument("--end", help="Shift end HH:MM.")
    pa.add_argument("--task", help="What was done.")

    pe = sub.add_parser("edit", help="Edit an entry by id (or unique id prefix).")
    pe.add_argument("id")
    pe.add_argument("--who")
    pe.add_argument("--date")
    pe.add_argument("--start")
    pe.add_argument("--end")
    pe.add_argument("--hours")
    pe.add_argument("--task")

    prm = sub.add_parser("rm", help="Delete an entry by id.")
    prm.add_argument("id")

    pl = sub.add_parser("list", help="List entries (optionally filtered).")
    pl.add_argument("--from", dest="start", help="Start date (inclusive).")
    pl.add_argument("--to", dest="end", help="End date (inclusive).")
    pl.add_argument("--who")

    pi = sub.add_parser("import", help="Ingest CSV/PDF from the inbox (preview, then --commit).")
    pi.add_argument("path", nargs="?", help="A specific file (default: scan inbox/).")
    pi.add_argument("--who", help="Attribute rows to this person (overrides file).")
    pi.add_argument("--source", help="Override the source tag stored on each row.")
    pi.add_argument("--commit", action="store_true", help="Actually write (default: dry run).")

    pg = sub.add_parser("generate", help="Render a timesheet from the store.")
    pg.add_argument("--from", dest="start", help="Start date (inclusive).")
    pg.add_argument("--to", dest="end", help="End date (inclusive).")
    pg.add_argument("--who", help="Only this person.")
    pg.add_argument("--format", choices=("md", "csv", "pdf", "all"), default="md",
                    help="Output format; 'all' writes md + csv + pdf.")
    pg.add_argument("--summary", help="Task Summary line (optional).")

    pb = sub.add_parser("bill", aliases=["invoice"],
                        help="Generate a client-facing invoice PDF from tracked hours.")
    pb.add_argument("--from", dest="start", help="Start date (inclusive).")
    pb.add_argument("--to", dest="end", help="End date (inclusive).")
    pb.add_argument("--who", help="Only this person.")
    pb.add_argument("--rate", type=float, help="USD/hr override (default: config billing rate).")

    par = sub.add_parser("archive",
                         help="Move a sent period's rendered files into archive/<weeks>/.")
    par.add_argument("--from", dest="start", help="Start date (inclusive).")
    par.add_argument("--to", dest="end", help="End date (inclusive).")
    par.add_argument("--who", help="Only this person's files.")

    sub.add_parser("status", help="Show hours-to-date and any open sessions.")
    return p


COMMANDS = {
    "init": cmd_init, "login": cmd_login, "in": cmd_login,
    "logout": cmd_logout, "out": cmd_logout, "add": cmd_add, "edit": cmd_edit,
    "rm": cmd_rm, "list": cmd_list, "import": cmd_import,
    "generate": cmd_generate, "status": cmd_status,
    "bill": cmd_bill, "invoice": cmd_bill, "archive": cmd_archive,
}


def main() -> None:
    args = build_parser().parse_args()
    COMMANDS[args.command](args)


if __name__ == "__main__":
    main()
