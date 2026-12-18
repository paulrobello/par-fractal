#!/usr/bin/env python3
"""Publish this crate to crates.io, or report whether it needs publishing.

A re-run of a release workflow meets a version crates.io already holds, and
`cargo publish` fails on it. The workflows used to swallow that failure along
with every other one, and to skip on the version alone, so a tree that had
moved on without a version bump read as already published.

This script packages the crate and asks crates.io about the exact version:

NEW        the version is not on crates.io
IDENTICAL  crates.io holds it and its files equal this tree's package
STALE      crates.io holds it and the files differ: bump the version
YANKED     crates.io holds it, yanked: bump the version

Without --publish it only reports. With --publish it runs `cargo publish` for
a NEW crate, and accepts a failed publish only when the error is exactly
"already published" and crates.io's copy is IDENTICAL to this tree.

Exit codes: 0 nothing is left to publish, 1 STALE, YANKED or a rejected
publish, 2 cargo or the network failed, so crates.io's state is unknown.
"""

from __future__ import annotations

import http.client
import io
import json
import os
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

# Cargo writes these into every package; they describe the packaging, not the crate.
IGNORED_FILES = frozenset({"Cargo.lock", "Cargo.toml.orig", ".cargo_vcs_info.json"})
VERSION_URL = "https://crates.io/api/v1/crates/{name}/{version}"
CRATE_URL = "https://static.crates.io/crates/{name}/{name}-{version}.crate"
# crates.io answers 403 to a request without a User-Agent.
USER_AGENT = "par-fractal-release-ci"
HTTP_TIMEOUT_SECONDS = 60


class ToolFailure(RuntimeError):
    """A cargo or network failure that says nothing about the crate on crates.io."""


def cargo(*args: str) -> tuple[int, str]:
    """The exit code and combined output of a cargo command run in the working tree."""
    try:
        result = subprocess.run(["cargo", *args], capture_output=True, encoding="utf-8", check=False)
    except FileNotFoundError as error:
        raise ToolFailure("cargo not found on PATH") from error
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def cargo_or_fail(*args: str) -> str:
    """The combined output of a cargo command that has to succeed."""
    code, output = cargo(*args)
    if code != 0:
        raise ToolFailure(f"`cargo {' '.join(args)}` exited {code}:\n{output}")
    return output


def request(url: str) -> bytes | None:
    """The body at url, or None when it answers 404."""
    http_request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(http_request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise ToolFailure(f"crates.io answered HTTP {error.code} for {url}") from error
    except (OSError, http.client.HTTPException) as error:
        raise ToolFailure(f"could not reach {url}: {error}") from error


def crate_files(data: bytes) -> dict[str, bytes]:
    """Path relative to the package root -> content, for every file in a .crate tarball."""
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar.getmembers():
            parts = member.name.split("/", 1)
            if not (member.isfile() and len(parts) == 2) or parts[1] in IGNORED_FILES:
                continue
            stream = tar.extractfile(member)
            assert stream is not None
            files[parts[1]] = stream.read()
    return files


def package_crate() -> tuple[str, str, dict[str, bytes]]:
    """Name, version and packaged files of the package whose manifest sits at the workspace root."""
    metadata = json.loads(cargo_or_fail("metadata", "--no-deps", "--format-version", "1"))
    root_manifest = (Path(metadata["workspace_root"]) / "Cargo.toml").resolve()
    package = next(
        p for p in metadata["packages"] if Path(p["manifest_path"]).resolve() == root_manifest
    )
    name, version = package["name"], package["version"]
    # The workflows build the package with `cargo publish --dry-run`; only its file list is needed here.
    cargo_or_fail("package", "--no-verify", "--allow-dirty")
    tarball = Path(metadata["target_directory"]) / "package" / f"{name}-{version}.crate"
    return name, version, crate_files(tarball.read_bytes())


def published_state(name: str, version: str, packaged: dict[str, bytes]) -> tuple[str, list[str]]:
    """The state of this version on crates.io, and the paths whose content differs from the package."""
    listing = request(VERSION_URL.format(name=name, version=version))
    if listing is None:
        return "NEW", []
    try:
        yanked = json.loads(listing)["version"]["yanked"]
    except (ValueError, KeyError, TypeError) as error:
        raise ToolFailure(f"crates.io's listing of {name} {version} does not parse: {error}") from error
    if yanked:
        return "YANKED", []
    published_crate = request(CRATE_URL.format(name=name, version=version))
    if published_crate is None:
        raise ToolFailure(f"crates.io lists {name} {version} but serves no crate file for it")
    published = crate_files(published_crate)
    differing = sorted(
        path for path in packaged.keys() | published.keys() if packaged.get(path) != published.get(path)
    )
    return ("STALE" if differing else "IDENTICAL"), differing


def already_published(output: str, name: str, version: str) -> bool:
    """Whether a failed `cargo publish` output is the already-published error for this crate and version.

    cargo's own check writes `crate NAME@VERSION already exists on ...`. A version that
    reaches crates.io between that check and the upload gets crates.io's own
    `crate version `VERSION` is already uploaded`.
    """
    return (
        f"crate {name}@{version} already exists on" in output
        or f"crate version `{version}` is already uploaded" in output
    )


def publish(name: str, version: str, packaged: dict[str, bytes]) -> tuple[int, str, list[str]]:
    """Run `cargo publish` for a NEW crate: the exit code, the state on crates.io, the differing paths."""
    code, output = cargo("publish")
    print(output.rstrip("\n"))
    if code == 0:
        return 0, "PUBLISHED", []
    if not already_published(output, name, version):
        return 1, "REJECTED", []
    # The version reached crates.io after the check. It counts as published only when it is this package.
    state, differing = published_state(name, version, packaged)
    return int(state != "IDENTICAL"), state, differing


def describe(name: str, version: str, state: str, differing: list[str], code: int) -> None:
    """Print the verdict, as a workflow error when it failed, with the paths behind a STALE one."""
    label = f"{name} {version}"
    verdicts = {
        "NEW": f"{label} is not on crates.io",
        "IDENTICAL": f"{label} is on crates.io and identical to this tree",
        "PUBLISHED": f"{label} was published to crates.io",
        "STALE": f"{label} is on crates.io but differs from this tree; bump the version",
        "YANKED": f"{label} is yanked on crates.io; bump the version",
        "REJECTED": f"{label} was rejected by crates.io; see the cargo publish output above",
    }
    print(f"::{'error' if code else 'notice'}::{verdicts[state]}")
    for path in differing:
        print(f"  {path}")


def main() -> int:
    if sys.argv[1:] not in ([], ["--publish"]):
        print(f"usage: {Path(sys.argv[0]).name} [--publish]", file=sys.stderr)
        return 2
    publish_requested = sys.argv[1:] == ["--publish"]
    try:
        name, version, packaged = package_crate()
        state, differing = published_state(name, version, packaged)
        github_output = os.environ.get("GITHUB_OUTPUT")
        if github_output:
            with open(github_output, "a", encoding="utf-8") as handle:
                handle.write(f"exists={'false' if state == 'NEW' else 'true'}\n")
        if state == "NEW" and publish_requested:
            code, state, differing = publish(name, version, packaged)
        else:
            code = int(state in ("STALE", "YANKED"))
    except (ToolFailure, OSError, tarfile.TarError) as failure:
        print(f"::error::{failure}", file=sys.stderr)
        return 2
    describe(name, version, state, differing, code)
    return code


if __name__ == "__main__":
    sys.exit(main())
