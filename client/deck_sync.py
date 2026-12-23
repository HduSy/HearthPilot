"""Refresh deck profiles from the latest Hearthstone Decks.log."""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

try:
    from .hs_config import find_latest_session_dir, find_logs_root
    from .menu_tracker import decode_deckstring_format
except ImportError:
    from hs_config import find_latest_session_dir, find_logs_root
    from menu_tracker import decode_deckstring_format

DECK_ID_RE = re.compile(r"#\s*Deck ID:\s*(\d+)")
DECK_CODE_RE = re.compile(r"^[A-Za-z0-9+/=]{20,}$")
HEARTHPILOT_SUFFIX = "-HearthPilot"


def _read_varint(data, index):
    value = 0
    for shift in range(0, 64, 7):
        if index >= len(data):
            raise ValueError("truncated deck code")
        byte = data[index]
        index += 1
        value |= (byte & 0x7F) << shift
        if byte & 0x80 == 0:
            return value, index
    raise ValueError("deck code varint too long")


def deck_main_count(code):
    """Count the main-deck cards in a Hearthstone deckstring."""
    try:
        raw = base64.b64decode(code.strip(), validate=True)
        if not raw or raw[0] != 0:
            return 0
        index = 1
        version, index = _read_varint(raw, index)
        if version != 1:
            return 0
        _format, index = _read_varint(raw, index)
        heroes, index = _read_varint(raw, index)
        for _ in range(heroes):
            _, index = _read_varint(raw, index)
        total = 0
        for copies in (1, 2):
            count, index = _read_varint(raw, index)
            for _ in range(count):
                _, index = _read_varint(raw, index)
            total += count * copies
        many, index = _read_varint(raw, index)
        for _ in range(many):
            _, index = _read_varint(raw, index)
            quantity, index = _read_varint(raw, index)
            total += quantity
        return total
    except (ValueError, IndexError):
        return 0


def parse_decklog(text):
    """Read ### Name / # Deck ID / code triples from Decks.log text."""
    entries = []
    by_id = {}
    name = None
    deck_id = None
    for raw in text.splitlines():
        line = raw.strip()
        if "### " in line:
            name = line.split("### ", 1)[1].strip()
            deck_id = None
            continue
        found_id = DECK_ID_RE.search(line)
        if found_id:
            deck_id = found_id.group(1)
            continue
        if not name or not deck_id:
            continue
        token = line.split()[-1] if line.split() else ""
        if not DECK_CODE_RE.match(token):
            continue
        entry = {"name": name, "id": deck_id, "code": token}
        if deck_id in by_id:
            by_id[deck_id].update(entry)
        else:
            by_id[deck_id] = entry
            entries.append(entry)
        name = None
        deck_id = None
    return entries


def _profile_key(name, used):
    base = f"{name.strip()}{HEARTHPILOT_SUFFIX}"
    key = base
    number = 1
    while key in used:
        number += 1
        key = f"{name.strip()} ({number}){HEARTHPILOT_SUFFIX}"
    used.add(key)
    return key


def _lookup_cards_with_dossier(codes, app_dir):
    """Use the existing Experiment deck-dossier command to decode/validate new codes."""
    unique = list(dict.fromkeys(c for c in codes if c))
    if not unique:
        return {}
    root = Path(app_dir).resolve().parent
    exp = root / "exp"
    dll = exp / "bin" / "Release" / "net10.0" / "Experiment.dll"
    standard = exp / "standard-decks-v3722.json"
    dotnet = shutil.which("dotnet")
    if not dotnet and (root / ".dotnet" / "dotnet").is_file():
        dotnet = str(root / ".dotnet" / "dotnet")
    if not (dotnet and dll.is_file() and standard.is_file()):
        return {}
    env = os.environ.copy()
    if (root / ".dotnet").is_dir():
        env.setdefault("DOTNET_ROOT", str(root / ".dotnet"))
        env["PATH"] = str(root / ".dotnet") + os.pathsep + env.get("PATH", "")
    env.setdefault("DOTNET_CLI_HOME", str(root / ".dotnet-home"))
    try:
        base = json.loads(standard.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    payload = {}
    # deck-dossier's lab deck reader expects 防战 to be present in the same map.
    if isinstance(base, dict) and "防战" in base:
        payload["防战"] = base["防战"]
    labels = {}
    for index, code in enumerate(unique):
        label = f"__hearthpilot_sync_{index}"
        payload[label] = code
        labels[label] = code
    result = {}
    try:
        with tempfile.TemporaryDirectory(prefix="hearthpilot-decks-") as tmp:
            deck_file = Path(tmp) / "decks.json"
            deck_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            for label, code in labels.items():
                out = Path(tmp) / f"{label}.json"
                try:
                    cp = subprocess.run(
                        [dotnet, str(dll), "deck-dossier", str(deck_file), label, str(out)],
                        cwd=str(exp), env=env, capture_output=True, text=True, timeout=30,
                    )
                except (OSError, subprocess.TimeoutExpired):
                    continue
                if cp.returncode != 0 or not out.is_file():
                    continue
                try:
                    doc = json.loads(out.read_text(encoding="utf-8"))
                    cards = [c["id"] for c in doc.get("cards", []) for _ in range(int(c.get("count", 0)))]
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                if cards:
                    result[code] = cards
    except OSError:
        return result
    return result


def _legal_standard_size(count, cards):
    if count == 30:
        return True
    return count == 40 and "TIME_005" in set(cards)


def sync_user_decks(cfg, write_path=None, session_dir=None, lookup=None, app_dir=None):
    """Rebuild cfg['profiles'] from the latest Decks.log; return True when changed."""
    app_dir = Path(app_dir or Path(__file__).resolve().parent).resolve()
    if session_dir is None:
        try:
            root = find_logs_root(cfg.get("logs_root") or None)
            session_dir = find_latest_session_dir(root)
        except (OSError, ValueError):
            return False
    if session_dir is None:
        return False
    decks_file = Path(session_dir) / "Decks.log"
    try:
        entries = parse_decklog(decks_file.read_text(encoding="utf-8", errors="ignore"))
    except OSError:
        return False
    if not entries:
        return False

    old_profiles = cfg.get("profiles") if isinstance(cfg.get("profiles"), dict) else {}
    old_cards_by_code = {}
    for profile in old_profiles.values():
        if not isinstance(profile, dict):
            continue
        code = profile.get("deck_code")
        cards = profile.get("own_deck_cards")
        if code and isinstance(cards, list) and cards:
            old_cards_by_code.setdefault(code, list(cards))

    candidates = []
    for entry in entries:
        code = entry["code"]
        if decode_deckstring_format(code) != "STANDARD":
            continue
        count = deck_main_count(code)
        if count not in (30, 40):
            continue
        candidates.append((entry, count))
    if not candidates:
        return False

    missing = [code for entry, _count in candidates if (code := entry["code"]) not in old_cards_by_code]
    new_cards = {}
    if missing:
        try:
            new_cards = lookup(missing) if lookup is not None else _lookup_cards_with_dossier(missing, app_dir)
        except Exception:
            new_cards = {}

    profiles = {}
    used_keys = set()
    code_to_key = {}
    for entry, count in candidates:
        code = entry["code"]
        cards = old_cards_by_code.get(code) or new_cards.get(code)
        if not cards or len(cards) != count or not _legal_standard_size(count, cards):
            continue
        name = (entry.get("name") or "Custom").strip() or "Custom"
        key = _profile_key(name, used_keys)
        profiles[key] = {"deck_name": name, "deck_code": code, "own_deck_cards": list(cards)}
        code_to_key[code] = key
    if not profiles:
        return False

    old_active = cfg.get("active_profile")
    old_active_code = None
    if isinstance(old_profiles.get(old_active), dict):
        old_active_code = old_profiles[old_active].get("deck_code")
    new_active = old_active if old_active in profiles else code_to_key.get(old_active_code)
    if new_active is None:
        new_active = next(iter(profiles))
    if profiles == old_profiles and new_active == old_active:
        return False
    cfg["profiles"] = profiles
    cfg["active_profile"] = new_active
    if write_path is not None:
        Path(write_path).write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True
