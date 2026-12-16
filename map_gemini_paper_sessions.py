#!/usr/bin/env python3
"""Copy 2-summaries-gemini files to 4-summaries-renamed-gemini under their
final Antigravity conversation names.

Antigravity keeps its data in ~/.gemini/antigravity:
  conversations/<id>.db       one SQLite file per conversation; each tool call
                              the model makes is a protobuf message
                              {1: call id, 2: tool name, 3: JSON arguments}
                              inside steps.step_payload
  conversation_summaries.db   conversation titles (table conversation_summaries)
  annotations/<id>.pbtxt      title:"..." written when a conversation is renamed
"""

import codecs
import json
import os
import re
import sqlite3
from pathlib import Path

from map_codex_paper_sessions import PREFIX, PROJECT, run


SUMMARIES = PROJECT / "2-summaries-gemini"
RENAMED = PROJECT / "4-summaries-renamed-gemini"
# Conversations before the split wrote to 2-summaries/; those files were moved
# to 2-summaries-gemini/ under the same names.
SOURCE_DIRS = {SUMMARIES.name, "2-summaries"}
IGNORED_CONVERSATIONS = set()
IGNORED_SOURCES = set()
# Same as the Codex WRITE_RE (cat > file, mv old file), for either directory.
WRITE_RE = re.compile(
    r"(?:^|&&|;)\s*(?:cat\s+>(?!>)|mv\s+(?:'[^']*'|\"[^\"]*\"|\S+)\s+)"
    r"\s*(['\"]?)([^'\"\s]*2-summaries(?:-gemini)?/[^'\"\n]+?\.md)\1",
    re.M,
)


ANTIGRAVITY = Path(os.environ.get("ANTIGRAVITY_HOME", Path.home() / ".gemini" / "antigravity"))
CALL_RE = re.compile(rb"call_\d+\x12")
TITLE_RE = re.compile(r'^\s*title:\s*"((?:[^"\\]|\\.)*)"', re.M)


def connect(path):
    return sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)


def varint(data, pos):
    value = shift = 0
    while pos < len(data):
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7
    raise ValueError("truncated varint")


def tool_calls(blob):
    """Yield (tool name, arguments dict) for every tool call in a step payload."""
    for match in CALL_RE.finditer(blob):
        try:
            size, pos = varint(blob, match.end())
            name = blob[pos:pos + size].decode()
            pos += size
            if blob[pos:pos + 1] != b"\x1a":
                continue
            size, pos = varint(blob, pos + 1)
            args = json.loads(blob[pos:pos + size])
        except (ValueError, UnicodeDecodeError):
            continue
        if isinstance(args, dict):
            yield name, args


def created_files(db):
    """Summary files the conversation created (not appended to or edited)."""
    names = set()
    with connect(db) as conn:
        for (blob,) in conn.execute("SELECT step_payload FROM steps WHERE step_payload IS NOT NULL"):
            for name, args in tool_calls(blob):
                if name == "write_file" and not args.get("Append"):
                    names.add(str(args.get("Path") or args.get("TargetFile") or ""))
                elif name == "run_command":
                    script = str(args.get("CommandLine", ""))
                    names.update(match.group(2) for match in WRITE_RE.finditer(script))
    paths = {SUMMARIES / Path(name).name for name in names if Path(name).parent.name in SOURCE_DIRS}
    return {path for path in paths if path.suffix == ".md" and path.is_file()}


def titles():
    names = {}
    with connect(ANTIGRAVITY / "conversation_summaries.db") as conn:
        for conv_id, title in conn.execute("SELECT conversation_id, title FROM conversation_summaries"):
            names[conv_id] = title or ""
    for note in (ANTIGRAVITY / "annotations").glob("*.pbtxt"):
        match = TITLE_RE.search(note.read_text(encoding="utf-8", errors="ignore"))
        if match:
            names[note.stem] = codecs.escape_decode(match.group(1).encode())[0].decode("utf-8", "replace")
    return names


def mappings():
    if not (ANTIGRAVITY / "conversations").is_dir() or not SUMMARIES.is_dir():
        raise RuntimeError("Antigravity conversations or 2-summaries directory not found")

    names = titles()
    result, creators = [], {}
    for db in sorted((ANTIGRAVITY / "conversations").glob("*.db")):
        conv_id = db.stem
        if conv_id in IGNORED_CONVERSATIONS:
            continue
        paths = {path for path in created_files(db) if path.name not in IGNORED_SOURCES}
        title = names.get(conv_id, "").strip()
        for path in paths:
            creators[path] = title
        if not title.startswith(PREFIX):
            continue
        if len(paths) != 1:
            print(f"Skipped {conv_id} ({title}): expected one source file, found {len(paths)}")
            continue
        source = next(iter(paths))
        target = RENAMED / f"{title.replace('/', '_')}.md"
        result.append((source, target))
    return result, creators


def main():
    run(mappings, __doc__, SUMMARIES, RENAMED, ignored_sources=IGNORED_SOURCES)


if __name__ == "__main__":
    main()
