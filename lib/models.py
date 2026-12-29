"""Machine-local subagent model tiers: clone file, published table, and `sync.sh models`."""
import json
import os
import shutil
import subprocess
import sys

TIERS = ("cheap", "standard", "capable")
PROVIDERS = ("claude", "codex", "gemini", "cursor")
LOCAL_NAME = "models.local.json"
CLAUDE_ALIASES = ("inherit", "haiku", "sonnet", "opus", "fable")


def local_path(root):
    return os.path.join(root, LOCAL_NAME)


def publish_path():
    """Published table: `$XDG_CONFIG_HOME/devflow/models.json`, else `~/.config/devflow/models.json`."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return os.path.join(xdg, "devflow", "models.json")
    return os.path.expanduser("~/.config/devflow/models.json")


def tilde_publish_path(tilde):
    return tilde(publish_path())


def load_local(root):
    path = local_path(root)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        sys.exit(f"{LOCAL_NAME}: {e}")
    return validate_table(data, LOCAL_NAME, require_all_keys=False)


def validate_table(data, label, require_all_keys=False):
    if not isinstance(data, dict):
        sys.exit(f"{label}: expected an object of provider rows")
    out = {}
    for name, row in data.items():
        if name not in PROVIDERS:
            sys.exit(f"{label}: unknown provider {name!r} (known: {', '.join(PROVIDERS)})")
        if not isinstance(row, dict):
            sys.exit(f"{label}: {name} must be an object with cheap, standard, capable")
        extra = [k for k in row if k not in TIERS]
        if extra:
            sys.exit(f"{label}: {name} has unknown keys: {', '.join(extra)}")
        missing = [t for t in TIERS if t not in row]
        if missing:
            sys.exit(f"{label}: {name} missing {', '.join(missing)}")
        cleaned = {}
        for tier in TIERS:
            value = row[tier]
            if not isinstance(value, str) or not value.strip():
                sys.exit(f"{label}: {name}.{tier} must be a non-empty string")
            cleaned[tier] = value.strip()
        out[name] = cleaned
    if require_all_keys and not out:
        sys.exit(f"{label}: no provider rows")
    return out


def selected_slice(table, selected):
    missing = [p for p in selected if p not in table]
    return {p: table[p] for p in selected if p in table}, missing


def write_json(path, data, write_atomic):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    write_atomic(path, json.dumps(data, indent=2) + "\n")


def publish(root, selected, write_atomic, tilde, dry=False):
    """Publish selected provider rows. Returns a status line, or None if there is no clone file."""
    table = load_local(root)
    dest = publish_path()
    shown = tilde(dest)
    if table is None:
        return None
    sliced, missing = selected_slice(table, selected)
    if missing:
        print(f"WARN models: {LOCAL_NAME} has no row for selected provider(s): {', '.join(missing)}")
    if not sliced:
        return f"WARN models: nothing to publish to {shown}"
    if dry:
        return f"would publish models to {shown}"
    write_json(dest, sliced, write_atomic)
    return f"published models to {shown}"


def remove_published(tilde, dry=False):
    dest = publish_path()
    shown = tilde(dest)
    if not os.path.lexists(dest):
        return None
    if dry:
        return f"would remove {shown}"
    os.remove(dest)
    parent = os.path.dirname(dest)
    try:
        os.rmdir(parent)
    except OSError:
        pass
    return f"removed {shown}"


def live_choices(provider):
    """Best-effort live slug list for the interactive prompt. Empty if the tool cannot list."""
    if provider == "claude":
        return list(CLAUDE_ALIASES)
    if provider == "cursor":
        return _run_list(["agent", "models"]) or _run_list(["cursor-agent", "models"])
    if provider == "codex":
        return _codex_models()
    if provider == "gemini":
        return _run_list(["gemini", "models"])
    return []


def _run_list(argv):
    if not shutil.which(argv[0]):
        return []
    try:
        r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if r.returncode != 0:
        return []
    return _parse_model_lines(r.stdout)


def _codex_models():
    if not shutil.which("codex"):
        return []
    try:
        r = subprocess.run(["codex", "debug", "models"], capture_output=True, text=True,
                           encoding="utf-8", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if r.returncode != 0:
        return []
    text = r.stdout.strip()
    try:
        data = json.loads(text)
    except ValueError:
        return _parse_model_lines(text)
    models = data.get("models") if isinstance(data, dict) else data
    out = []
    if isinstance(models, list):
        for item in models:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                slug = item.get("slug") or item.get("id") or item.get("name")
                if slug:
                    out.append(str(slug))
    return out


def _parse_model_lines(text):
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.lower().startswith(("available", "tip:", "usage:")):
            continue
        slug = line.split(" - ", 1)[0].strip()
        if slug and " " not in slug:
            out.append(slug)
    return out


def configure(root, selected, write_atomic, tilde, dry=False):
    """Ask for each selected provider's three tiers, write the clone file, publish."""
    current = load_local(root) or {}
    updated = dict(current)
    print("devflow models" + (" (dry run)" if dry else ""))
    print("Enter keeps the default. Type a slug, or inherit for the session model.")
    for provider in selected:
        choices = live_choices(provider)
        print(f"\n{provider}:")
        if choices:
            shown = choices if len(choices) <= 20 else choices[:20] + ["…"]
            print("  available: " + ", ".join(shown))
            if len(choices) > 20:
                print(f"  ({len(choices)} models; type a slug from the tool's list)")
        else:
            print("  no live list; type a slug the current tool accepts, or inherit")
        row = dict(current.get(provider) or {})
        for tier in TIERS:
            default = row.get(tier) or "inherit"
            try:
                raw = input(f"  {tier} [{default}]: ")
            except EOFError:
                sys.exit("models: no input (run ./sync.sh models in a terminal, or write models.local.json)")
            value = raw.strip() or default
            if choices and value != "inherit" and value not in choices:
                print(f"  WARN {value!r} is not in the live list; keeping it anyway")
            row[tier] = value
        updated[provider] = row
    validate_table(updated, LOCAL_NAME)
    if dry:
        print(f"would write {LOCAL_NAME}")
        status = publish_preview(updated, selected, tilde)
        if status:
            print(status)
        return
    write_json(local_path(root), updated, write_atomic)
    print(f"wrote {LOCAL_NAME}")
    status = publish(root, selected, write_atomic, tilde, dry=False)
    if status:
        print(status)


def publish_preview(table, selected, tilde):
    sliced, missing = selected_slice(table, selected)
    shown = tilde(publish_path())
    if missing:
        print(f"WARN models: no row for selected provider(s): {', '.join(missing)}")
    if not sliced:
        return f"WARN models: nothing to publish to {shown}"
    return f"would publish models to {shown}"
