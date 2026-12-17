#!/usr/bin/env python3
"""Copy 2-summaries files under their final Codex / ChatGPT Work session names.

Codex Desktop and ChatGPT Work both keep their session logs in ~/.codex
(sessions/**/rollout-*.jsonl, older ones compressed to .jsonl.zst), and both
record the final thread names in ~/.codex/session_index.jsonl.
"""

import argparse
import filecmp
import json
import os
import re
import shutil
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


PROJECT = Path(__file__).resolve().parent
SUMMARIES = PROJECT / "2-summaries"
RENAMED = PROJECT / "3-summaries-renamed"
CODEX = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
PREFIX = "文献总结 - "
CACHE_PATH = RENAMED / ".map-state"
CACHE_VERSION = 1
UUID_RE = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$", re.I)
# Sessions and 2-summaries/ files handled manually in 3-summaries-renamed/
# (e.g. truncated/missing year, missing prefix, or unnamed sessions). Ignored
# here so re-running the script neither recreates bad names nor reports them.
IGNORED_SESSIONS = {
    "01a1c195-3b80-7300-b92f-188a6861a6f1",  # truncated at 60 chars (- 2…)
    "01a13e2c-2cf4-7481-86dc-943631ffab4a",  # missing year (- 2026)
    "01a11a72-fb8a-7cf3-8079-41127bd141a3",  # missing year (- 2020)
    "01a1cef3-1133-77b1-b1dd-045d1394a3b6",  # missing "文献总结 - " prefix
    "01a1f1ee-7274-71b3-b85b-acf7ed41721c",  # unnamed session (NbTaTi/NbTaTiV creep, 2026)
    "01a1f1ec-6c3d-7560-b9ef-825a8eb57f16",  # unnamed session (Vanadium strengthening, 2020)
}
IGNORED_SOURCES = {
    "文献总结_Al-Ti、Al-Ta、Al-Zr、Al-Nb和Al-Hf二元金属间化合物体系的修正嵌入原子法原子间势_2022.md",
    "文献总结_难熔复杂浓集合金中的短程有序位错迁移率与断裂抗力_2026.md",
    "文献总结_模型FCC高熵合金中的化学短程有序强化_2020.md",
    "文献总结_利用机器学习原子间势研究MoCrTiAl难熔高熵合金中的有序化_2026.md",
    "文献总结_NbTaTi和NbTaTiV难熔复杂浓集合金的拉伸蠕变性能_2026.md",
    "文献总结_钒是面心立方和体心立方高熵合金的最佳强化元素_2020.md",
}
# A summary counts as created by a session only if the session added it
# (FileChange "add", which covers apply_patch), wrote it with ``cat > file`` or
# renamed it with ``mv old file`` (including via a shell variable) or an inline
# Python rename (``new = Path(...); new.write_text(...); old.unlink()``).
# Mere mentions, e.g. in ``ls`` output of later sessions, do not count.
WRITE_RE = re.compile(
    r"(?:^|&&|;)\s*(?:cat\s+>(?!>)|mv\s+(?:'[^']*'|\"[^\"]*\"|\S+)\s+)"
    r"\s*(['\"]?)([^'\"\s]*2-summaries/[^'\"\n]+?\.md)\1",
    re.M,
)
SH_VAR_RE = re.compile(
    r"(?:^|&&|;)\s*([A-Za-z_]\w*)=(['\"]?)([^'\"\s;]*2-summaries/[^'\"\n]+?\.md)\2",
    re.M,
)
PY_PATH_RE = re.compile(
    r"\b([A-Za-z_]\w*)\s*=\s*Path\(\s*(['\"])([^'\"\n]*2-summaries/[^'\"\n]+?\.md)\2\s*\)"
)


def extract_written_paths(script):
    expanded = script
    for var, _, val in SH_VAR_RE.findall(script):
        expanded = expanded.replace(f"${{{var}}}", val).replace(f"${var}", val)
    found = {match.group(2) for match in WRITE_RE.finditer(expanded)}
    if ".unlink(" in script:
        for var, _, val in PY_PATH_RE.findall(script):
            if re.search(rf"\b{re.escape(var)}\.write_(?:text|bytes)\s*\(", script):
                found.add(val)
    return found


def read_bytes(log):
    if log.suffix == ".zst":
        result = subprocess.run(["zstd", "-dcq", str(log)], capture_output=True, check=True)
        return result.stdout
    return log.read_bytes()


def thread_cwds():
    db = CODEX / "state_5.sqlite"
    if not db.is_file():
        return {}
    try:
        with sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True) as conn:
            return dict(conn.execute("SELECT id, cwd FROM threads"))
    except sqlite3.Error:
        return {}


def load_cache():
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("version") == CACHE_VERSION and isinstance(data.get("logs"), dict):
            return data["logs"]
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return {}


def save_cache(entries):
    if not RENAMED.is_dir():
        return
    try:
        tmp = CACHE_PATH.with_suffix(".map-state.tmp")
        tmp.write_text(json.dumps({"version": CACHE_VERSION, "logs": entries}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CACHE_PATH)
    except OSError:
        pass


def final_names():
    names = {}
    with (CODEX / "session_index.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                item = json.loads(line)
                names[item["id"]] = item.get("thread_name", "")  # last entry wins
    return names


def scan_log(log):
    raw = read_bytes(log)
    first_nl = raw.find(b"\n")
    first_line = raw if first_nl == -1 else raw[:first_nl]
    meta = json.loads(first_line).get("payload", {}) if first_line else {}
    if meta.get("cwd") != str(PROJECT):
        return None, []

    needle = f"{SUMMARIES.name}/".encode("utf-8")
    if needle not in raw:
        return meta.get("id"), []

    names = set()
    for bline in raw.splitlines():
        if needle not in bline:
            continue
        try:
            payload = json.loads(bline).get("payload", {})
        except json.JSONDecodeError:
            continue
        item = payload.get("item") if isinstance(payload, dict) else None
        if not isinstance(item, dict):
            continue
        if item.get("type") == "FileChange":
            for path, change in (item.get("changes") or {}).items():
                if isinstance(change, dict) and change.get("type") == "add":
                    names.add(path)
        elif item.get("type") == "CommandExecution":
            command = item.get("command")
            script = command[-1] if isinstance(command, list) and command else ""
            names.update(extract_written_paths(str(script)))

    filenames = sorted(
        {
            Path(name).name
            for name in names
            if Path(name).parent.name == SUMMARIES.name and Path(name).suffix == ".md"
        }
    )
    return meta.get("id"), filenames


def mappings():
    if not CODEX.is_dir() or not SUMMARIES.is_dir():
        raise RuntimeError("Codex session records or 2-summaries directory not found")

    names = final_names()
    cwds = thread_cwds()
    target_cwd = str(PROJECT)
    logs = sorted(CODEX.glob("sessions/**/*.jsonl*")) + sorted(CODEX.glob("archived_sessions/*.jsonl*"))

    candidates = []
    for log in logs:
        match = UUID_RE.search(log.name.split(".jsonl", 1)[0])
        sid = match.group(1) if match else None
        if sid in IGNORED_SESSIONS:
            continue
        if sid in cwds and cwds[sid] != target_cwd:
            continue
        candidates.append(log)

    cache = load_cache()
    parsed = {}
    to_scan = []
    stats = {}
    for log in candidates:
        st = log.stat()
        key = str(log)
        stats[key] = (st.st_mtime_ns, st.st_size)
        cached = cache.get(key)
        if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
            parsed[key] = (cached[2], cached[3])
        else:
            to_scan.append(log)

    if to_scan:
        with ThreadPoolExecutor() as pool:
            for log, info in zip(to_scan, pool.map(scan_log, to_scan)):
                parsed[str(log)] = info

    new_cache = {key: [stats[key][0], stats[key][1], parsed[key][0], parsed[key][1]] for key in stats}
    if to_scan or len(new_cache) != len(cache):
        save_cache(new_cache)

    result, creators = [], {}
    for log in candidates:
        session_id, filenames = parsed[str(log)]
        if not session_id or session_id in IGNORED_SESSIONS:
            continue
        paths = {SUMMARIES / name for name in filenames if name not in IGNORED_SOURCES and (SUMMARIES / name).is_file()}
        title = names.get(session_id, "").strip()
        for path in paths:
            creators[path] = title
        if not title.startswith(PREFIX):
            continue
        if len(paths) != 1:
            print(f"Skipped {session_id} ({title}): expected one source file, found {len(paths)}")
            continue
        source = next(iter(paths))
        target = RENAMED / f"{title.replace('/', '_')}.md"
        result.append((source, target))
    return result, creators


def run(get_mappings, description, summaries=SUMMARIES, renamed=RENAMED, ignored_sources=()):
    """Copy (source, target) pairs from get_mappings() and report the rest.

    get_mappings returns (pairs, creators); creators maps each summary file
    created by a session to that session's title.
    """
    parser = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="show mappings without copying")
    parser.add_argument("--force", action="store_true", help="overwrite targets whose content differs from the source")
    args = parser.parse_args()

    pairs, creators = get_mappings()
    sources = [source for source, _ in pairs]
    targets = [target for _, target in pairs]
    if len(set(sources)) != len(sources) or len(set(targets)) != len(targets):
        raise RuntimeError("Multiple sessions map to the same source or target")

    if not args.dry_run:
        renamed.mkdir(exist_ok=True)
    copied, differing = 0, []
    for source, target in pairs:
        if target.exists() and filecmp.cmp(source, target, shallow=False):
            continue
        if target.exists() and not args.force:
            differing.append((source, target))
            continue
        if not args.dry_run:
            shutil.copy2(source, target)
        copied += 1
        print(f"{source.name} -> {target.name}")

    ignored = {summaries / name for name in ignored_sources}
    unmatched = sorted(set(summaries.glob("*.md")) - set(sources) - ignored)
    for path in unmatched:
        creator = f" (session title: {creators[path]})" if path in creators else ""
        print(f"Unmatched source: {path.name}{creator}")
    for source, target in differing:
        note = "source is newer, merge by hand" if source.stat().st_mtime > target.stat().st_mtime else "edited copy"
        print(f"Kept ({note}; --force overwrites): {target.name}")
    action = "Would copy" if args.dry_run else "Copied"
    print(f"{len(pairs)} mapped, {action.lower()} {copied}, {len(differing)} differing, {len(unmatched)} unmatched")


def main():
    run(mappings, __doc__, ignored_sources=IGNORED_SOURCES)


if __name__ == "__main__":
    main()
