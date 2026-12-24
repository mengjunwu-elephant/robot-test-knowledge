"""Shared distribution policy. Paths are relative to the canonical skills tree."""
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "packaging/skill-files.json"
PUBLIC = ("testcase-iteration", "pytest-generation", "report-generation")


def read_policy(raw):
    policy = json.loads(raw)
    if not isinstance(policy, dict) or policy.get("schema_version") != 1 or policy.get("skills") != list(PUBLIC):
        raise ValueError("invalid public skill registry")
    paths = policy.get("files")
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths) or sorted(set(paths)) != paths:
        raise ValueError("skill file list must be sorted and unique")
    for path in paths:
        parts = PurePosixPath(path).parts
        if (len(parts) < 2 or parts[0] not in PUBLIC or ".." in parts or "\\" in path
                or ":" in path or PurePosixPath(path).as_posix() != path):
            raise ValueError("invalid skill path " + path)
    templates = policy.get("template_sha256")
    if not isinstance(templates, dict) or set(templates) != {p for p in paths if p.endswith((".xlsx", ".docx"))}:
        raise ValueError("template hash set mismatch")
    if any(not re.fullmatch("[0-9a-f]{64}", str(h)) for h in templates.values()):
        raise ValueError("invalid template hash")
    entries = {path for path in paths if path.endswith("/SKILL.md")}
    if entries != {name + "/SKILL.md" for name in PUBLIC}:
        raise ValueError("unexpected public skill entry")
    for name in PUBLIC:
        for filename in ("SKILL.md", "agents/openai.yaml"):
            if name + "/" + filename not in paths:
                raise ValueError("missing skill entry " + name + "/" + filename)
    return policy


def inventory(root):
    data = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError("symlink in skill " + relative)
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError("not a regular file " + relative)
        if path.suffix == ".pyc" and path.parent.name == "__pycache__":
            continue
        data[relative] = path.read_bytes()
    return data


def check_files(data, policy, names=PUBLIC):
    expected = {p for p in policy["files"] if p.split("/", 1)[0] in names}
    extra = sorted(data.keys() - expected)
    missing = sorted(expected - data.keys())
    if extra or missing:
        raise ValueError(f"skill file mismatch. extra={extra} missing={missing}")
    for path, digest in policy["template_sha256"].items():
        if path in expected and hashlib.sha256(data[path]).hexdigest() != digest:
            raise ValueError("template hash mismatch " + path)


def checked_worktree(root):
    policy = read_policy((root / MANIFEST).read_bytes())
    source = inventory(root / "skills")
    mirror = inventory(root / ".agents/skills")
    check_files(source, policy)
    check_files(mirror, policy)
    for name in source:
        if source[name] != mirror[name]:
            raise ValueError("mirror mismatch " + name)
    return source


def check_revision(data, manifest):
    if manifest is not None:
        policy = read_policy(manifest)
        check_files(data, policy)
        return policy["skills"]
    # Only the two reviewed pre-registry layouts have a fallback.
    legacy = read_policy((ROOT / "packaging/legacy-skill-files.json").read_bytes())
    names = PUBLIC if "report-generation/SKILL.md" in data else PUBLIC[:2]
    check_files(data, legacy, names)
    return list(names)
