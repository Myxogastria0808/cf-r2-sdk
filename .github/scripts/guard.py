"""Check dependency changes without running any code of the dependencies.

usage: guard.py <base git revision>

Fails if, compared with the base revision, Cargo.lock
  - gains a crate which does not come from crates.io,
  - gains a version which is yanked or younger than MIN_AGE_DAYS
    (a version which fixes a known vulnerability of the base is exempt),
  - gains a known vulnerability,
or if the major version of a dependency in the public API changes without a
major version bump of this crate.
"""

import datetime
import json
import pathlib
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request

MIN_AGE_DAYS = 7
CRATES_IO = "registry+https://github.com/rust-lang/crates.io-index"
PUBLIC_DEPENDENCIES = ["aws-sdk-s3"]


def show(revision, path):
    return subprocess.run(
        ["git", "show", f"{revision}:{path}"], check=True, capture_output=True, text=True
    ).stdout


def packages(lock):
    # packages without a source are the crates of this repository
    return {
        (p["name"], p["version"], p["source"])
        for p in tomllib.loads(lock)["package"]
        if "source" in p
    }


def vulnerabilities(lock):
    """Return {(advisory id, crate name)}."""
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory, "Cargo.lock")
        path.write_text(lock)
        # exits with 1 if there are vulnerabilities, so rely on the output
        result = subprocess.run(
            ["cargo-audit", "audit", "--json", "--file", str(path)],
            capture_output=True,
            text=True,
        )
    try:
        found = json.loads(result.stdout)["vulnerabilities"]["list"]
    except (ValueError, KeyError):
        sys.exit(f"cargo-audit failed:\n{result.stderr}")
    return {(v["advisory"]["id"], v["package"]["name"]) for v in found}


def index_entry(name, version):
    lower = name.lower()
    if len(lower) <= 2:
        prefix = str(len(lower))
    elif len(lower) == 3:
        prefix = f"3/{lower[0]}"
    else:
        prefix = f"{lower[:2]}/{lower[2:4]}"
    request = urllib.request.Request(
        f"https://index.crates.io/{prefix}/{lower}",
        headers={"User-Agent": "dependency-guard"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                lines = response.read().decode().splitlines()
            break
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2**attempt)
    return next((e for e in map(json.loads, lines) if e["vers"] == version), None)


def major(version):
    parts = version.lstrip("^=~ ").split(".")
    # 0.x releases are breaking in the minor version
    return tuple(parts[:2]) if parts[0] == "0" else (parts[0],)


def requirement(manifest, name):
    dependency = manifest["dependencies"].get(name)
    return dependency["version"] if isinstance(dependency, dict) else dependency


def main():
    base = sys.argv[1]
    old_lock, new_lock = show(base, "Cargo.lock"), pathlib.Path("Cargo.lock").read_text()
    old_manifest = tomllib.loads(show(base, "Cargo.toml"))
    new_manifest = tomllib.loads(pathlib.Path("Cargo.toml").read_text())
    errors = []

    old_vulnerabilities = vulnerabilities(old_lock)
    new_vulnerabilities = vulnerabilities(new_lock)
    for advisory, name in sorted(new_vulnerabilities - old_vulnerabilities):
        errors.append(f"{name}: new vulnerability {advisory}")
    for advisory, name in sorted(new_vulnerabilities & old_vulnerabilities):
        print(f"::warning::{name}: {advisory} is not fixed yet")
    fixed = {name for _, name in old_vulnerabilities - new_vulnerabilities}

    now = datetime.datetime.now(datetime.timezone.utc)
    added = sorted(packages(new_lock) - packages(old_lock))
    print(f"{len(added)} new crate versions compared with {base}")
    for name, version, source in added:
        crate = f"{name} {version}"
        if source != CRATES_IO:
            errors.append(f"{crate}: does not come from crates.io ({source})")
            continue
        entry = index_entry(name, version)
        if entry is None or not entry.get("pubtime"):
            errors.append(f"{crate}: publish time is unknown")
            continue
        if entry["yanked"]:
            errors.append(f"{crate}: yanked")
        age = now - datetime.datetime.fromisoformat(entry["pubtime"])
        if age < datetime.timedelta(days=MIN_AGE_DAYS):
            if name in fixed:
                print(f"::notice::{crate}: {age.days} days old, allowed as a security fix")
            else:
                errors.append(f"{crate}: only {age.days} days old")

    for name in PUBLIC_DEPENDENCIES:
        old, new = requirement(old_manifest, name), requirement(new_manifest, name)
        if old and new and major(old) != major(new):
            if major(old_manifest["package"]["version"]) == major(
                new_manifest["package"]["version"]
            ):
                errors.append(f"{name} {old} -> {new}: needs a major version bump of this crate")

    for error in errors:
        print(f"::error::{error}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
