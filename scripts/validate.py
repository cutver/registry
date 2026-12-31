#!/usr/bin/env python3
"""Validate Cutver registry entry files.

Each entry lives at ``plugins/<name>.toml`` and indexes a Cutver plugin
regardless of source language. Entries default to ``runtime = "wasm"``
(backward-compatible with existing Cutver clients) and also support
``runtime = "process"`` plugins invoked via a local command. This script uses
only the Python standard library and performs no network access.
"""

from __future__ import annotations

import glob
import json
import re
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_TIERS = ("official", "verified", "community")
ALLOWED_RUNTIMES = ("wasm", "process")
ALLOWED_CAPABILITIES = ("manifest.v1", "lifecycle.v1", "changelog.v1", "versioning.v1", "forge.v1")

NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
GLOB_MAGIC_RE = re.compile(r"[*?[]")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
# The canonical semver.org grammar, anchored.
SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)


def _is_nonempty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def _is_https_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _validate_repository(path: Path, value: object, errors: list[str]) -> None:
    if not _is_nonempty_str(value):
        errors.append(f"{path}: repository: expected a non-empty https:// URL")
    elif not _is_https_url(value):
        errors.append(
            f"{path}: repository: expected an https:// URL, found {value!r}"
        )


def _validate_release(
    path: Path,
    index: int,
    release: object,
    errors: list[str],
    *,
    require_wasm: bool,
    require_sha256: bool,
) -> str | None:
    """Validate one [[release]] table and return its version when valid."""
    prefix = f"{path}: release[{index}]"
    if not isinstance(release, dict):
        errors.append(f"{prefix}: expected a table with version, url and optional sha256")
        return None

    version: str | None = None
    raw_version = release.get("version")
    if not _is_nonempty_str(raw_version):
        errors.append(
            f"{prefix}.version: expected a non-empty semver string, "
            f"found {raw_version!r}"
        )
    elif not SEMVER_RE.match(raw_version):
        errors.append(
            f"{prefix}.version: expected a semver like 0.1.0, found {raw_version!r}"
        )
    else:
        version = raw_version

    raw_url = release.get("url")
    if not _is_nonempty_str(raw_url):
        suffix_hint = " ending in .wasm" if require_wasm else ""
        errors.append(f"{prefix}.url: expected a non-empty https:// URL{suffix_hint}")
    elif not _is_https_url(raw_url):
        errors.append(
            f"{prefix}.url: expected an https:// URL, found {raw_url!r}"
        )
    elif require_wasm and not urlparse(raw_url).path.endswith(".wasm"):
        errors.append(
            f"{prefix}.url: expected a URL whose path ends in .wasm, "
            f"found {raw_url!r}"
        )

    raw_sha = release.get("sha256")
    if raw_sha is None:
        if require_sha256:
            errors.append(
                f"{prefix}.sha256: expected 64 lowercase hexadecimal characters"
            )
    elif not _is_nonempty_str(raw_sha) or not SHA256_RE.match(raw_sha):
        errors.append(
            f"{prefix}.sha256: expected 64 lowercase hexadecimal characters, "
            f"found {raw_sha!r}"
        )

    return version


def validate_entry(path: Path, data: dict) -> list[str]:
    """Return every validation problem found in a parsed entry, if any."""
    errors: list[str] = []

    name = data.get("name")
    if not _is_nonempty_str(name):
        errors.append(f"{path}: name: expected a non-empty string")
    else:
        if not NAME_RE.match(name):
            errors.append(
                f"{path}: name: expected only ASCII letters, digits, hyphens "
                f"and underscores, found {name!r}"
            )
        if name != path.stem:
            errors.append(
                f"{path}: name: expected {path.stem!r} (the file name) but "
                f"found {name!r}"
            )

    if not _is_nonempty_str(data.get("description")):
        errors.append(f"{path}: description: expected a non-empty string")

    if not _is_nonempty_str(data.get("author")):
        errors.append(f"{path}: author: expected a non-empty string")

    _validate_repository(path, data.get("repository"), errors)

    tier = data.get("tier")
    if not _is_nonempty_str(tier):
        errors.append(
            f"{path}: tier: expected one of {', '.join(ALLOWED_TIERS)}"
        )
    elif tier not in ALLOWED_TIERS:
        errors.append(
            f"{path}: tier: expected one of {', '.join(ALLOWED_TIERS)}, "
            f"found {tier!r}"
        )

    runtime = data.get("runtime", "wasm")
    if not _is_nonempty_str(runtime) or runtime not in ALLOWED_RUNTIMES:
        errors.append(
            f"{path}: runtime: expected one of {', '.join(ALLOWED_RUNTIMES)}, "
            f"found {runtime!r}"
        )
        runtime = "wasm"

    capabilities = data.get("capabilities")
    if not isinstance(capabilities, list) or not capabilities:
        errors.append(
            f"{path}: capabilities: expected a non-empty list drawn from "
            f"{', '.join(ALLOWED_CAPABILITIES)}"
        )
    else:
        for capability in capabilities:
            if not isinstance(capability, str) or capability not in ALLOWED_CAPABILITIES:
                errors.append(
                    f"{path}: capabilities: expected only "
                    f"{', '.join(ALLOWED_CAPABILITIES)}, found {capability!r}"
                )

    if runtime == "process":
        command = data.get("command")
        if (
            not isinstance(command, list)
            or not command
            or not all(_is_nonempty_str(part) for part in command)
        ):
            errors.append(
                f"{path}: command: expected a non-empty list of non-empty strings "
                "for runtime = 'process'"
            )

        install = data.get("install")
        if install is not None and not _is_nonempty_str(install):
            errors.append(f"{path}: install: expected a non-empty string when present")

        releases = data.get("release")
        if releases is None:
            return errors
        if not isinstance(releases, list):
            errors.append(f"{path}: release: expected a list of [[release]] tables")
            return errors
        require_wasm = False
        require_sha256 = False
    else:
        releases = data.get("release")
        if not isinstance(releases, list) or not releases:
            errors.append(
                f"{path}: release: expected at least one [[release]] table"
            )
            return errors
        require_wasm = True
        require_sha256 = True

    seen_versions: dict[str, int] = {}
    for index, release in enumerate(releases):
        version = _validate_release(
            path,
            index,
            release,
            errors,
            require_wasm=require_wasm,
            require_sha256=require_sha256,
        )
        if version is None:
            continue
        if version in seen_versions:
            errors.append(
                f"{path}: release[{index}].version: duplicate version {version!r} "
                f"already declared at release[{seen_versions[version]}]"
            )
        else:
            seen_versions[version] = index

    return errors


def _expand_arguments(arguments: list[str]) -> list[Path]:
    """Expand glob patterns; keep plain paths literal so typos still error."""
    paths: list[Path] = []
    for argument in arguments:
        if GLOB_MAGIC_RE.search(argument):
            paths.extend(Path(match) for match in sorted(glob.glob(argument)))
        else:
            paths.append(Path(argument))
    return paths


def validate_index(index_path: Path, entry_paths: list[Path]) -> list[str]:
    """Validate the catalog index file against the exact set of entry stems."""
    try:
        with index_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return [f"{index_path}: error: file not found"]
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{index_path}: error: invalid JSON: {exc}"]

    errors: list[str] = []
    if not isinstance(data, dict):
        return [f"{index_path}: expected a JSON object"]

    if data.get("schemaVersion") != 1:
        errors.append(
            f"{index_path}: schemaVersion: expected 1, found {data.get('schemaVersion')!r}"
        )

    plugins = data.get("plugins")
    if not isinstance(plugins, list) or not all(_is_nonempty_str(p) for p in plugins):
        errors.append(f"{index_path}: plugins: expected a list of non-empty strings")
        return errors

    if len(plugins) != len(set(plugins)):
        errors.append(f"{index_path}: plugins: duplicate plugin names found")

    if plugins != sorted(plugins):
        errors.append(f"{index_path}: plugins: list must be sorted alphabetically")

    expected = sorted(path.stem for path in entry_paths)
    if sorted(set(plugins)) != expected:
        errors.append(
            f"{index_path}: plugins: expected exact match with entry files {expected}, "
            f"found {sorted(set(plugins))}"
        )

    return errors


def _parse_cli(argv: list[str]) -> tuple[Path | None, list[str]]:
    """Parse optional ``--index <path>`` followed by entry path arguments."""
    args = argv[1:]
    index_path: Path | None = None
    raw_entries: list[str] = []
    i = 0
    while i < len(args):
        if args[i] == "--index":
            if i + 1 >= len(args):
                raise ValueError("--index requires a path argument")
            index_path = Path(args[i + 1])
            i += 2
            continue
        raw_entries.append(args[i])
        i += 1
    return index_path, raw_entries


def main(argv: list[str]) -> int:
    try:
        index_path, raw_entries = _parse_cli(argv)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1

    paths = _expand_arguments(raw_entries)
    if not paths:
        if index_path is not None:
            errors = validate_index(index_path, [])
            if errors:
                for error in errors:
                    print(error)
                return 1
        print("No entries to validate: the registry is empty.")
        return 0

    failed = 0
    for path in paths:
        try:
            with path.open("rb") as handle:
                data = tomllib.load(handle)
        except FileNotFoundError:
            print(f"{path}: error: file not found")
            failed += 1
            continue
        except tomllib.TOMLDecodeError as exc:
            print(f"{path}: error: invalid TOML: {exc}")
            failed += 1
            continue

        errors = validate_entry(path, data)
        if errors:
            failed += 1
            for error in errors:
                print(error)

    if index_path is not None:
        index_errors = validate_index(index_path, paths)
        if index_errors:
            failed += 1
            for error in index_errors:
                print(error)

    if failed:
        print(f"{failed} of {len(paths)} entries failed validation.")
        return 1

    print(f"Validated {len(paths)} entries successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
