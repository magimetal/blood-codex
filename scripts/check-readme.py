"""Validate and run the committed Codex README in an independent Blood project."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/magimetal/blood-codex.git"
CAPS = "[.Clock, .Fs, .Net, .Process, .Random, .Scheduler]"


def block(readme, heading):
    section = re.search(rf"(?ms)^## {heading}\n(.*?)(?=^## |\Z)", readme)
    blocks = re.findall(r"(?ms)^\x60{3}blood\n(.*?)^\x60{3}$", section[1]) if section else []
    if len(blocks) != 1:
        raise SystemExit(f"Expected one Blood block under ## {heading}")
    return blocks[0]


def tokens(text):
    # Match strings before comments so https:// stays intact.
    pattern = r'"(?:\\.|[^"\\])*"|//[^\n]*|[A-Za-z_]\w*|[^\s]'
    return [t for t in re.findall(pattern, text) if not t.startswith("//")]


HTTP = {"http": CAPS, "schedule": "[.Clock]", "tls": "[.Fs]", "tls.io": "[.Fs, .Net]"}


def grant(target):
    route = '"codex", "http"' + (f', "{target}"' if target != "http" else "")
    return f'Grant {{ source: .Blood, via: [{route}], caps: {HTTP[target]} }}'


def validate_install(manifest):
    # This checker accepts the one documented example, not arbitrary manifests.
    grants = "\n".join(grant(target) for target in HTTP)
    expected = f'''Package {{
        name: "demo"
        entry: "demo.main"
        toolchain: "0.0.29"
        caps: {CAPS}
        deps: [Dep {{ name: "codex", source: .Git {{
            url: "{URL}"
            rev: "FULL_COMMIT_SHA"
        }}, allow_ffi: true, caps: {CAPS} }}]
        grants: [{grants}]
    }}'''
    if tokens(manifest) != tokens(expected):
        raise ValueError("Install must pin the root Codex package, explicitly allow its FFI, "
                         "and use exactly the four source-qualified .Blood HTTP grants")


def negative_controls(manifest):
    text = " ".join(tokens(manifest))
    target = " ".join(tokens(grant("tls.io")))
    wide = target.replace("[ . Fs , . Net ]", "[ . Fs , . Net , . Process ]")
    cases = {
        "missing tls.io grant": text.replace(target, ""),
        "wider tls.io grant": text.replace(target, wide),
        "wrong tls.io source": text.replace(target, target.replace(". Blood", ". Git")),
        "missing FFI opt-in": text.replace("allow_ffi : true ,", ""),
    }
    for label, example in cases.items():
        try:
            validate_install(example)
        except ValueError:
            print(f"PASS: rejected {label}", flush=True)
        else:
            raise SystemExit(f"Accepted {label}")
    validate_install("// caps: [.Env]\n" + text + " // caps: [.Process]")
    print("PASS: whole-line and trailing comments do not count as grants", flush=True)


def lock_records(text):
    records = {}
    for record in re.findall(r"LockedDep\s*\{([^{}]*)\}", text):
        fields = re.findall(r"(?m)^\s+(\w+): (.+)$", record)
        entry = dict(fields)
        name = entry["name"].strip('"')
        if len(entry) != len(fields) or name in records:
            raise SystemExit(f"Duplicate lock field or dependency: {name}")
        records[name] = entry
    return records


def validate_lock(locked, library, url, pin):
    records = lock_records(locked)
    codex = records.pop("codex", {})
    expected = {"name": '"codex"', "version": '"0.1.0"', "url": f'"{url}"', "commit": f'"{pin}"',
                "caps": CAPS, "allow_ffi": "true", "deps": '["http"]'}
    digest = codex.pop("hash", "")
    path = codex.pop("path", '"."')
    if codex != expected or path != '"."' or not re.fullmatch(r'"blake3:[a-f0-9]{64}"', digest):
        raise SystemExit(f"Unexpected Codex dependency or lock permissions: {codex}")
    reference = lock_records(library)
    if set(records) != {*HTTP, "html"} or records.keys() != reference.keys():
        raise SystemExit("Unexpected packages in the library or consumer dependency graph")
    for name, entry in records.items():
        if (entry != reference[name] or entry.get("caps") != HTTP.get(name)
                or entry["url"] != '"https://github.com/anomalyco/blood.git"'
                or {"allow_ffi", "allow_callbacks"} & entry.keys()):
            raise SystemExit(f"Unexpected transitive source or authority in the consumer lock: {entry}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--local", action="store_true", help="use a disposable Git copy of HEAD")
    mode.add_argument("--public", action="store_true", help="fetch HEAD from the canonical HTTPS URL")
    args = parser.parse_args()

    # No ambient Git URL rewrites, credential helpers, Blood overrides or package cache.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "BLOOD_"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_ALLOW_PROTOCOL="https:file" if args.local else "https",
               BLOOD_TOOLCHAIN="0.0.29", BLOOD_TOOLCHAIN_AUTO="0")

    def git(*argv):
        return subprocess.check_output(["git", *argv], cwd=ROOT, env=env, text=True)

    pin = git("rev-parse", "HEAD").strip()
    readme = git("show", f"{pin}:README.md")
    manifest = block(readme, "Install")
    try:
        validate_install(manifest)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    if args.local:
        negative_controls(manifest)
    manifest = manifest.replace('"FULL_COMMIT_SHA"', f'"{pin}"')
    # Pass only the explicit compiler wrapper, not ambient BLOOD_* settings.
    env["BLOOD_CC"] = str(ROOT / "scripts/openssl-cc")

    with tempfile.TemporaryDirectory(prefix="codex-readme-") as scratch:
        folder = Path(scratch).resolve()
        if any((p / name).exists() for p in folder.parents
               for name in (".git", "package.blood", "workspace.blood")):
            raise SystemExit("Set TMPDIR outside any Git checkout or Blood workspace")
        env.update(BLOOD_PKG_CACHE=str(folder / "cache"), BLOOD_DB=str(folder / "store"))
        url = URL
        if args.local:
            bare = folder / "source.git"
            url = bare.as_uri()
            if "%" in url:
                raise SystemExit("Use a TMPDIR without spaces or special characters for the local Git fixture")
            git("clone", "--quiet", "--bare", "--no-local", str(ROOT), str(bare))
            manifest = manifest.replace(f'"{URL}"', f'"{url}"')
            env["BLOOD_PKG_ALLOW_LOCAL"] = "1"
            # Check the mutation before any Blood command runs.
            with_app, count = re.subn(r"(?m)^([ 	]*deps: \[)",
                                      r'\g<1>Dep { name: "magi.app" }, ', manifest)
            if count != 1:
                raise SystemExit('Cannot insert the magi.app negative control: '
                                 'expected one "deps: [" field in Install.')

        demo = folder / "demo"
        demo.mkdir()
        package = demo / "package.blood"
        package.write_text(manifest, encoding="utf-8")
        (demo / "main.blood").write_text(block(readme, "Example"), encoding="utf-8")
        print(f"README consumer: {url} @ {pin}; project: {demo}; fresh package cache", flush=True)

        def blood(*argv, capture=False):
            cmd = ["blood", *argv]
            print("+", " ".join(cmd), flush=True)
            result = subprocess.run(cmd, cwd=demo, env=env, stdin=subprocess.DEVNULL, text=True,
                                    stdout=subprocess.PIPE if capture else None,
                                    stderr=subprocess.STDOUT if capture else None)
            if capture:
                print(result.stdout, end="", flush=True)
            print(f"exit={result.returncode}", flush=True)
            if not capture:
                result.check_returncode()
            return result

        blood("pkg", "lock")
        lock = demo / "package.lock"
        locked = lock.read_text(encoding="utf-8")
        print(locked, end="", flush=True)
        validate_lock(locked, git("show", f"{pin}:package.lock"), url, pin)

        if args.local:
            # The local fixture must not be able to resolve an unpinned app package.
            package.write_text(with_app, encoding="utf-8")
            result = blood("pkg", "lock", capture=True)
            if result.returncode == 0 or "magi.app" not in result.stdout:
                raise SystemExit("Expected the source-free app dependency to fail resolution")
            package.write_text(manifest, encoding="utf-8")
            blood("pkg", "lock")
            if lock.read_text(encoding="utf-8") != locked:
                raise SystemExit("Consumer lock changed after removing the negative control")

        blood("check")
        blood("run", "--release", "--frozen")


if __name__ == "__main__":
    main()
