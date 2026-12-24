"""Register this unpacked plugin in a personal marketplace. No network or hardware."""
import argparse, hashlib, json, os, re, shutil, tempfile
from pathlib import Path
NAME = "robot-test-knowledge"
# Win32 paths without extended-length support must leave room for the NUL and
# (for directories) a possible 8.3 filename. Check before any installation writes.
WINDOWS_FILE_LIMIT = 259 if os.name == "nt" else None
WINDOWS_DIRECTORY_LIMIT = 247 if os.name == "nt" else None

def check_destination_paths(dest, catalog, payload):
    staged = dest.parent/".install-XXXXXXXX"/"payload"
    files = [dest/name for name in payload] + [staged/name for name in payload]
    files += [catalog, catalog.with_name("marketplace.before-robot-test-knowledge.json"),
              catalog.parent/"marketplace-XXXXXXXX.json"]
    directories = [p.parent for p in files]
    for paths, limit in ((files, WINDOWS_FILE_LIMIT), (directories, WINDOWS_DIRECTORY_LIMIT)):
        if limit is not None and any(len(str(p)) > limit for p in paths):
            raise ValueError("Windows installation path is too long; choose a shorter "
                             "--user-root path. No installation files were written.")
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def guard(root, target):
    root = root.absolute()
    target = target.absolute()
    if not target.is_relative_to(root):
        raise ValueError("destination outside selected user directory")
    for part in [target, *target.parents]:
        if part == root.parent:
            break
        if part.is_symlink():
            raise ValueError("refusing symlink destination: " + str(part))
def check_existing(dest, payload, channel, catalog):
    """Classify an occupied version without moving it or rewriting its catalog."""
    if not dest.exists():
        return
    current = {p.relative_to(dest).as_posix(): p for p in dest.rglob("*") if p.is_file()}
    differences = set(current) ^ set(payload)
    differences.update(n for n in current.keys() & payload.keys() if digest(current[n]) != digest(payload[n]))
    if not differences:
        return
    try:
        old = json.loads((dest/"build-info.json").read_text(encoding="utf-8"))
        previous = old.get("channel") if isinstance(old, dict) else None
    except (OSError, ValueError):
        previous = None
    if channel == "release" and previous == "candidate":
        reason = "legacy candidate occupies release path"
        if differences - {"build-info.json", "package-manifest.json"}:
            reason += " (content differs, check local edits against the original candidate)"
    elif previous not in ("candidate", "release"):
        reason = "unknown installed source or partial installation"
    else:
        reason = "installed version changed, check local edits"
    raise FileExistsError(f"{reason}. Differences: {sorted(differences)}. Back up {dest} and "
                          f"{catalog}, verify hashes, then use a separate trial root or migrate manually. "
                          "No files replaced.")


def install(package, user_root=None, apply=False):
    package = Path(package).resolve()
    home = Path(user_root).absolute() if user_root is not None else Path.home()
    manifest = json.loads((package/"plugin.json").read_text(encoding="utf-8"))
    version = manifest["version"]
    if manifest["name"] != NAME or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("unexpected plugin identity")
    lock = json.loads((package/"package-manifest.json").read_text(encoding="utf-8"))
    if lock.get("name") != NAME or lock.get("version") != version:
        raise ValueError("package lock identity mismatch")
    names = lock["files"]
    if "plugin.json" not in names:
        raise ValueError("missing plugin manifest hash")
    # Preserve the complete verified payload. The lock is outside its own hash list.
    package_files = {"plugin.json", "update.py", "install.py", "Update.cmd", "build-info.json",
                     "Install.cmd", "INSTALL.md"}
    if not package_files.issubset(names):
        raise ValueError("missing required package files: " + str(sorted(package_files - names.keys())))
    payload = {"package-manifest.json": package/"package-manifest.json"}
    for name, sha in names.items():
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts or "\\" in name:
            raise ValueError("unsafe package path")
        p = package/rel
        if p.is_symlink() or not p.is_file() or digest(p) != sha:
            raise ValueError("package checksum mismatch: " + name)
        if name not in package_files and not name.startswith("skills/"):
            raise ValueError("unexpected package file: " + name)
        payload[name] = p
    for skill in ("testcase-iteration", "pytest-generation", "report-generation"):
        if f"skills/{skill}/SKILL.md" not in payload:
            raise ValueError("missing skill " + skill)
    identity = json.loads(payload["build-info.json"].read_text(encoding="utf-8"))
    channel = identity.get("channel")
    if channel not in ("candidate", "release") or identity.get("version") != version:
        raise ValueError("unknown build channel or version")
    summary = "".join(n+"\0"+sha+"\n" for n,sha in sorted(names.items()) if n != "build-info.json")
    fingerprint = hashlib.sha256(summary.encode()).hexdigest()
    if fingerprint != identity.get("payload_sha256"):
        raise ValueError("build payload fingerprint mismatch")
    trial = channel == "candidate"
    if trial and (user_root is None or home.resolve() == Path.home().resolve()):
        return {"build_info": identity, "applied": False, "registered": False,
                "next": "Candidate preview only. Supply --user-root with an isolated directory and --apply. "
                        "No personal files written."}
    if trial:
        dest = home/".codex/rtk-candidates"/(version+"-"+fingerprint[:16])
    else:
        dest = home/".codex/plugins/local"/NAME/version
    catalog = home/".agents/plugins/marketplace.json"
    check_destination_paths(dest, catalog, payload)
    guard(home, dest); guard(home, catalog)
    data = json.loads(catalog.read_text(encoding="utf-8")) if catalog.exists() else {
        "name": "personal-plugins",
        "interface": {"displayName": "个人技能包"},
        "plugins": []
    }
    if not isinstance(data.get("plugins"), list):
        raise ValueError("existing marketplace has no plugins list")
    entry = {"name": NAME, "source": {"source": "local",
             "path": "./" + dest.relative_to(home).as_posix()},
             "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
             "category": "Productivity"}
    existing = [e for e in data["plugins"] if e.get("name") == NAME]
    if len(existing) > 1:
        raise ValueError("duplicate existing plugin entries")
    register = True
    if existing:
        source = existing[0].get("source")
        if not isinstance(source, dict) or source.get("source") != "local":
            raise FileExistsError("same plugin name belongs to another source")
        oldpath = source.get("path", "")
        official = re.fullmatch(r"\./\.codex/plugins/local/robot-test-knowledge/(\d+\.\d+\.\d+)", oldpath)
        candidate = re.fullmatch(r"\./\.codex/rtk-candidates/\d+\.\d+\.\d+-[a-f0-9]{16}", oldpath)
        if not (official or candidate):
            raise FileExistsError("same plugin name belongs to another source")
        if official and trial:
            # Never redirect an already registered release, even in a test root.
            register = False
        elif official and tuple(map(int, official[1].split("."))) > tuple(map(int, version.split("."))):
            raise FileExistsError("refusing to downgrade registered release")
        data["plugins"] = [entry if e.get("name") == NAME else e for e in data["plugins"]]
    else:
        data["plugins"].append(entry)
    check_existing(dest, payload, channel, catalog)
    if apply:
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".install-", dir=dest.parent) as staging:
                staged = Path(staging)/"payload"
                staged.mkdir()
                for name, p in payload.items():
                    output = staged/name
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with output.open("xb") as f:
                        f.write(p.read_bytes())
                    if digest(output) != digest(p):
                        raise ValueError("staged checksum mismatch: " + name)
                # Never replace an existing version, including a concurrent install.
                if dest.exists():
                    raise FileExistsError("version appeared during installation; retry")
                staged.rename(dest)
    if apply and register and existing != [entry]:
        catalog.parent.mkdir(parents=True, exist_ok=True)
        if catalog.exists():
            backup = catalog.with_name("marketplace.before-robot-test-knowledge.json")
            if not backup.exists():
                shutil.copy2(catalog, backup)
        fd, temp = tempfile.mkstemp(prefix="marketplace-", suffix=".json", dir=catalog.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(temp, catalog)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    message = "Restart app, choose personal plugin source, then open a new chat."
    if trial:
        message = ("Isolated candidate only. Verify the test catalog and build-info.json." if register
                   else "Release registration preserved. Use a separate --user-root for trial registration.")
    return {"build_info":identity, "applied":apply, "registered":apply and register,
            "plugin_path":str(dest), "marketplace":str(catalog), "next":message}
if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--package", type=Path, default=Path(__file__).resolve().parent)
    p.add_argument("--user-root", type=Path)
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    try:
        print(json.dumps(install(a.package, a.user_root, a.apply), ensure_ascii=False, indent=2))
    except Exception as e:
        p.exit(1, "Installation stopped: " + str(e) + "\n")
