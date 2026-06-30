#!/usr/bin/env python3
"""
download_rbi_data.py
====================
Production-grade downloader for the RBI Bank-wise ATM/POS/Card Statistics dataset.

Source
------
  https://www.rbi.org.in/Scripts/ATMView.aspx

Mechanism
---------
The RBI page uses an ASP.NET form.  Clicking a year/month sidebar node calls
GetYearMonth(year, month) which sets two hidden fields (hdnYear, hdnMonth) and
submits the form.  month=0 means "All Months"; month=1..12 means Jan..Dec.
A single POST per month returns exactly one .XLSX download link.

Original filenames are preserved (e.g. ATMMAY20264894DAAE...XLSX).
A JSON manifest (download_manifest.json) acts as the audit log and enables
clean resumability without re-downloading existing valid files.

Usage
-----
  python download_rbi_data.py [--from YYYY-MM] [--to YYYY-MM] [--revalidate]

  Defaults: --from 2022-01  --to 2026-05

Dependencies
------------
  pip install requests beautifulsoup4 lxml
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

ROOT       = Path(__file__).parent
OUTPUT_DIR = ROOT / "data" / "raw"
LOG_FILE   = ROOT / "download_rbi_data.log"
MANIFEST   = ROOT / "download_manifest.json"

# ---------------------------------------------------------------------------
# RBI URLs
# ---------------------------------------------------------------------------

INDEX_URL    = "https://www.rbi.org.in/Scripts/ATMView.aspx"
RBIDOCS_BASE = "https://rbidocs.rbi.org.in"
RBI_BASE     = "https://www.rbi.org.in"

# Regex: any rbidocs ATM .XLSX URL (case-insensitive)
_XLSX_RE = re.compile(
    r"https?://rbidocs\.rbi\.org\.in/rdocs/ATM/DOCs/[^\s\"'<>]+\.XLSX",
    re.I,
)

# ---------------------------------------------------------------------------
# HTTP settings
# ---------------------------------------------------------------------------

REQUEST_DELAY  = 1.5   # polite gap between requests (seconds)
RETRY_ATTEMPTS = 3
RETRY_BACKOFF  = 6     # seconds between retries

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
    "Connection":      "keep-alive",
    "Referer":         RBI_BASE,
}

# ---------------------------------------------------------------------------
# Validation thresholds
# ---------------------------------------------------------------------------

MIN_FILE_BYTES = 5_000          # anything smaller is almost certainly an error page
XLSX_MAGIC     = b"PK\x03\x04"  # ZIP / OOXML magic bytes

# ---------------------------------------------------------------------------
# Calendar helpers
# ---------------------------------------------------------------------------

MONTH_ABBR = ["Jan","Feb","Mar","Apr","May","Jun",
               "Jul","Aug","Sep","Oct","Nov","Dec"]

MONTH_FULL = ["January","February","March","April","May","June",
              "July","August","September","October","November","December"]


def _iter_months(start: tuple[int,int], end: tuple[int,int]):
    """Yield (year, month_1indexed) from start to end inclusive."""
    y, m = start
    while (y, m) <= end:
        yield y, m
        m += 1
        if m > 12:
            m, y = 1, y + 1


def _month_key(year: int, month: int) -> str:
    """Canonical manifest key: 'Jan2022'."""
    return f"{MONTH_ABBR[month - 1]}{year}"


def _month_label(year: int, month: int) -> str:
    """Human label: 'January 2022'."""
    return f"{MONTH_FULL[month - 1]} {year}"


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def _setup_logging() -> logging.Logger:
    fmt     = "%(asctime)s  %(levelname)-8s  %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"
    logging.basicConfig(
        level=logging.INFO, format=fmt, datefmt=datefmt,
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return logging.getLogger("rbi_atm")


log = _setup_logging()


# ---------------------------------------------------------------------------
# Manifest (JSON audit log)
# ---------------------------------------------------------------------------

class DownloadManifest:
    """Persistent JSON mapping: month_key -> metadata dict."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._data: dict = {}
        if path.exists():
            try:
                self._data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                log.warning("Manifest unreadable — starting fresh.")
                self._data = {}

    def get(self, key: str) -> Optional[dict]:
        return self._data.get(key)

    def set(self, key: str, record: dict) -> None:
        self._data[key] = record
        self._save()

    def _save(self) -> None:
        self._path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def summary(self) -> dict:
        ok  = sum(1 for r in self._data.values() if r.get("valid"))
        bad = sum(1 for r in self._data.values() if not r.get("valid"))
        return {"total": len(self._data), "valid": ok, "invalid": bad}


# ---------------------------------------------------------------------------
# HTTP utilities
# ---------------------------------------------------------------------------

def _make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    return s


def _get(session: requests.Session, url: str,
         stream: bool = False, timeout: int = 30) -> requests.Response:
    """GET with exponential-backoff retry."""
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        try:
            r = session.get(url, stream=stream, timeout=timeout)
            if r.status_code == 200:
                return r
            log.warning("GET HTTP %s (attempt %d/%d): %s",
                        r.status_code, attempt, RETRY_ATTEMPTS, url)
        except requests.RequestException as exc:
            log.warning("GET error (attempt %d/%d): %s", attempt, RETRY_ATTEMPTS, exc)
        if attempt < RETRY_ATTEMPTS:
            time.sleep(RETRY_BACKOFF * attempt)
    raise RuntimeError(f"GET failed after {RETRY_ATTEMPTS} attempts: {url}")


def _post(session: requests.Session, url: str, data: dict,
          timeout: int = 30) -> requests.Response:
    """POST with exponential-backoff retry."""
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        try:
            r = session.post(url, data=data, timeout=timeout)
            if r.status_code == 200:
                return r
            log.warning("POST HTTP %s (attempt %d/%d): %s",
                        r.status_code, attempt, RETRY_ATTEMPTS, url)
        except requests.RequestException as exc:
            log.warning("POST error (attempt %d/%d): %s", attempt, RETRY_ATTEMPTS, exc)
        if attempt < RETRY_ATTEMPTS:
            time.sleep(RETRY_BACKOFF * attempt)
    raise RuntimeError(f"POST failed after {RETRY_ATTEMPTS} attempts: {url}")


# ---------------------------------------------------------------------------
# Page interaction — ATM index form
# ---------------------------------------------------------------------------

class ATMIndexPage:
    """
    Manages the ASP.NET form state for ATMView.aspx and resolves
    XLSX download URLs per month via form POSTs.
    """

    def __init__(self, session: requests.Session) -> None:
        self._session = session
        self._base_form: dict = {}
        self._refresh()

    def _refresh(self) -> None:
        """(Re)load the index page to get fresh ViewState tokens."""
        log.debug("Refreshing ATMView form tokens...")
        r = _get(self._session, INDEX_URL)
        time.sleep(REQUEST_DELAY)
        soup = BeautifulSoup(r.text, "lxml")
        self._base_form = {
            inp["name"]: inp.get("value", "")
            for inp in soup.find_all("input")
            if inp.get("name")
        }

    def fetch_xlsx_url(self, year: int, month: int) -> Optional[str]:
        """
        POST for the given year/month and return the XLSX download URL,
        or None if no file is available for that period.

        month: 1=January … 12=December
        """
        form = dict(self._base_form)
        form["hdnYear"]  = str(year)
        form["hdnMonth"] = str(month)

        r = _post(self._session, INDEX_URL, form)
        time.sleep(REQUEST_DELAY)

        # Update tokens from latest response to stay in sync
        soup = BeautifulSoup(r.text, "lxml")
        for key in ("__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION"):
            inp = soup.find("input", {"name": key})
            if inp:
                self._base_form[key] = inp.get("value", "")

        links = _XLSX_RE.findall(r.text)
        if not links:
            return None
        if len(links) > 1:
            log.debug("Multiple XLSX links found for %s-%02d; using first.", year, month)
        return links[0]


# ---------------------------------------------------------------------------
# File validation
# ---------------------------------------------------------------------------

def validate_file(path: Path) -> tuple[bool, str]:
    """
    Validate a downloaded XLSX file.

    Returns (ok: bool, reason: str).
    Checks:
      1. File exists and is non-empty (>= MIN_FILE_BYTES)
      2. First 4 bytes match the ZIP/OOXML magic number
      3. Python's zipfile module can open and read the central directory
    """
    if not path.exists():
        return False, "file does not exist"

    size = path.stat().st_size
    if size < MIN_FILE_BYTES:
        return False, f"too small ({size} bytes, min {MIN_FILE_BYTES})"

    try:
        with path.open("rb") as fh:
            magic = fh.read(4)
    except OSError as exc:
        return False, f"cannot read: {exc}"

    if magic != XLSX_MAGIC:
        return False, f"bad magic bytes: {magic!r}"

    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            if not names:
                return False, "ZIP archive is empty"
    except zipfile.BadZipFile as exc:
        return False, f"corrupt ZIP: {exc}"

    return True, f"ok ({size:,} bytes, {len(names)} ZIP entries)"


# ---------------------------------------------------------------------------
# Single-file download
# ---------------------------------------------------------------------------

def download_file(session: requests.Session, url: str, dest: Path) -> int:
    """
    Stream-download *url* to *dest* using an atomic temp-file swap.
    Returns the number of bytes written.
    Raises RuntimeError on failure.
    """
    tmp = dest.with_suffix(".tmp")
    try:
        r = _get(session, url, stream=True, timeout=120)
        ct = r.headers.get("Content-Type", "")
        cl = r.headers.get("Content-Length")
        hint = f" ({int(cl):,} B)" if cl else ""
        log.info("    -> %s%s  [%s]", url, hint, ct)

        written = 0
        with tmp.open("wb") as fh:
            for chunk in r.iter_content(chunk_size=131_072):
                fh.write(chunk)
                written += len(chunk)

        tmp.rename(dest)
        return written
    except Exception:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------------------
# CLI argument parsing
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download RBI Bank-wise ATM/POS/Card Statistics (monthly XLSX files)."
    )
    parser.add_argument(
        "--from", dest="start", default="2022-01", metavar="YYYY-MM",
        help="Start month inclusive (default: 2022-01)",
    )
    parser.add_argument(
        "--to", dest="end", default="2026-05", metavar="YYYY-MM",
        help="End month inclusive (default: 2026-05)",
    )
    parser.add_argument(
        "--revalidate", action="store_true",
        help="Re-run validation on all previously downloaded files and update manifest.",
    )
    return parser.parse_args()


def _parse_ym(s: str) -> tuple[int, int]:
    try:
        dt = datetime.strptime(s, "%Y-%m")
        return dt.year, dt.month
    except ValueError:
        raise SystemExit(f"Invalid date format {s!r} — expected YYYY-MM")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    args  = _parse_args()
    start = _parse_ym(args.start)
    end   = _parse_ym(args.end)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest = DownloadManifest(MANIFEST)
    session  = _make_session()
    page     = ATMIndexPage(session)

    total_months = sum(1 for _ in _iter_months(start, end))

    log.info("=" * 68)
    log.info("RBI Bank-wise ATM/POS/Card Statistics  |  Bulk downloader")
    log.info("Range    : %s %d  to  %s %d  (%d months)",
             MONTH_ABBR[start[1]-1], start[0],
             MONTH_ABBR[end[1]-1],   end[0],
             total_months)
    log.info("Output   : %s", OUTPUT_DIR.resolve())
    log.info("Manifest : %s", MANIFEST.resolve())
    log.info("Log      : %s", LOG_FILE.resolve())
    log.info("=" * 68)

    # ── Revalidate mode ────────────────────────────────────────────────────
    if args.revalidate:
        log.info("Revalidate mode: checking all manifest entries...")
        for key, rec in list(manifest._data.items()):
            fp = OUTPUT_DIR / rec.get("original_filename", "")
            ok, reason = validate_file(fp)
            rec["valid"] = ok
            rec["validation_note"] = reason
            manifest.set(key, rec)
            status = "OK" if ok else "FAIL"
            log.info("  [%s] %s  — %s", status, key, reason)
        log.info("Revalidation complete.  %s", manifest.summary())
        return

    # ── Download loop ───────────────────────────────────────────────────────
    stats = {"skipped": 0, "downloaded": 0, "unavailable": 0, "failed": 0}

    for year, month in _iter_months(start, end):
        key   = _month_key(year, month)
        label = _month_label(year, month)

        # Resumability: skip if manifest shows a valid prior download
        existing = manifest.get(key)
        if existing and existing.get("valid"):
            fp = OUTPUT_DIR / existing["original_filename"]
            if fp.exists() and fp.stat().st_size > 0:
                log.info("[SKIP]      %s  (%s)", key, existing["original_filename"])
                stats["skipped"] += 1
                continue
            # Manifest says valid but file missing — re-download
            log.warning("[REDOWNLOAD] %s  — manifest ok but file gone", key)

        log.info("[FETCH]     %s  (%s)", key, label)

        # ── Phase 1: resolve XLSX URL ───────────────────────────────────
        try:
            xlsx_url = page.fetch_xlsx_url(year, month)
        except RuntimeError as exc:
            log.error("[FAILED]    %s  — index POST error: %s", key, exc)
            manifest.set(key, {
                "year": year, "month": month, "label": label,
                "status": "failed", "valid": False,
                "error": str(exc),
                "downloaded_at": _now_iso(),
            })
            stats["failed"] += 1
            continue

        if not xlsx_url:
            log.warning("[MISSING]   %s  — no XLSX link returned (not yet published?)", key)
            manifest.set(key, {
                "year": year, "month": month, "label": label,
                "status": "unavailable", "valid": False,
                "downloaded_at": _now_iso(),
            })
            stats["unavailable"] += 1
            continue

        original_filename = Path(urlparse(xlsx_url).path).name
        dest = OUTPUT_DIR / original_filename

        # ── Phase 2: download ───────────────────────────────────────────
        try:
            bytes_written = download_file(session, xlsx_url, dest)
        except RuntimeError as exc:
            log.error("[FAILED]    %s  — download error: %s", key, exc)
            manifest.set(key, {
                "year": year, "month": month, "label": label,
                "status": "failed", "valid": False,
                "original_filename": original_filename,
                "download_url": xlsx_url,
                "downloaded_at": _now_iso(),
                "error": str(exc),
            })
            stats["failed"] += 1
            dest.unlink(missing_ok=True)
            continue

        # ── Phase 3: validate ───────────────────────────────────────────
        ok, reason = validate_file(dest)
        status_tag = "[DONE]     " if ok else "[INVALID]  "
        log.info("%s %s  |  %s  |  %s", status_tag, key, original_filename, reason)

        if not ok:
            log.error("    Validation FAILED: %s — file kept for inspection.", reason)

        manifest.set(key, {
            "year":              year,
            "month":             month,
            "label":             label,
            "status":            "ok" if ok else "invalid",
            "valid":             ok,
            "original_filename": original_filename,
            "download_url":      xlsx_url,
            "file_size_bytes":   bytes_written,
            "downloaded_at":     _now_iso(),
            "validation_note":   reason,
        })

        if ok:
            stats["downloaded"] += 1
        else:
            stats["failed"] += 1

        time.sleep(REQUEST_DELAY)

    # ── Summary ─────────────────────────────────────────────────────────────
    log.info("=" * 68)
    log.info("Run complete.")
    log.info("  Downloaded   : %d", stats["downloaded"])
    log.info("  Skipped      : %d  (already on disk, valid)", stats["skipped"])
    log.info("  Unavailable  : %d  (not yet published by RBI)", stats["unavailable"])
    log.info("  Failed       : %d  (network / validation error)", stats["failed"])
    log.info("Manifest       : %s", MANIFEST.name)
    log.info("=" * 68)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    main()
