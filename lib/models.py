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

# How each provider takes a subagent's reasoning effort (#74). A tuple lists the values a
# tier's separate "effort" may take; None means the provider has no separate effort, and the
# string is the error that explains where its effort goes instead.
EFFORT = {
    "claude": ("low", "medium", "high", "xhigh", "max"),
    "codex": ("low", "medium", "high", "xhigh", "max", "ultra"),
    "cursor": None,
    "gemini": None,
}
NO_EFFORT_HINT = {
    "cursor": "Cursor puts effort in the model name: pick a model name that includes it "
              "(e.g. claude-opus-5[effort=high] or grok-4.7-xhigh-fast) and drop the effort key",
    "gemini": "Gemini subagents can't be given an effort at dispatch: set thinkingLevel "
              "(or thinkingBudget) in Gemini's own settings and drop the effort key",
}
TIER_KEYS = ("model", "effort")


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
            cleaned[tier] = validate_tier(row[tier], name, f"{label}: {name}.{tier}")
        out[name] = cleaned
    if require_all_keys and not out:
        sys.exit(f"{label}: no provider rows")
    return out


def validate_tier(value, provider, where):
    """A tier is a model string, or {"model": ..., "effort": ...} where the provider takes a
    separate effort. Returns it as written (stripped); normalize() makes the object form."""
    if isinstance(value, str):
        if not value.strip():
            sys.exit(f"{where} must be a non-empty model string")
        return value.strip()
    if not isinstance(value, dict):
        sys.exit(f"{where} must be a model string or an object with model and effort")
    extra = [k for k in value if k not in TIER_KEYS]
    if extra:
        sys.exit(f"{where} has unknown keys: {', '.join(extra)} (known: {', '.join(TIER_KEYS)})")
    model = value.get("model")
    if not isinstance(model, str) or not model.strip():
        sys.exit(f"{where}.model must be a non-empty string")
    out = {"model": model.strip()}
    if "effort" in value:
        out["effort"] = validate_effort(value["effort"], provider, where)
    return out


def validate_effort(effort, provider, where):
    allowed = EFFORT[provider]
    if allowed is None:
        sys.exit(f"{where}: {provider} takes no separate effort. {NO_EFFORT_HINT[provider]}")
    if not isinstance(effort, str) or effort.strip() not in allowed:
        sys.exit(f"{where}.effort {effort!r} is not one of: {', '.join(allowed)}")
    return effort.strip()


def normalize(table):
    """The published shape: every tier an object, {"model": ...} plus "effort" when set."""
    return {p: {t: ({"model": v} if isinstance(v, str) else dict(v)) for t, v in row.items()}
            for p, row in table.items()}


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
    write_json(dest, normalize(sliced), write_atomic)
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
        allowed = EFFORT[provider]
        if allowed:
            print("  effort: " + ", ".join(allowed) + " (none: let the subagent use its usual effort)")
        row = dict(current.get(provider) or {})
        for tier in TIERS:
            old = row.get(tier)
            old_model = old.get("model") if isinstance(old, dict) else old
            old_effort = old.get("effort") if isinstance(old, dict) else None
            value = ask(f"  {tier} [{old_model or 'inherit'}]: ") or old_model or "inherit"
            if choices and value != "inherit" and value not in choices:
                print(f"  WARN {value!r} is not in the live list; keeping it anyway")
            if not allowed:
                row[tier] = value
                continue
            effort = ask(f"  {tier} effort [{old_effort or 'none'}]: ") or old_effort or "none"
            if effort == "none":
                row[tier] = value
            else:
                row[tier] = {"model": value, "effort": validate_effort(
                    effort, provider, f"models: {provider}.{tier}")}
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


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        sys.exit("models: no input (run ./sync.sh models in a terminal, or write models.local.json)")


def publish_preview(table, selected, tilde):
    sliced, missing = selected_slice(table, selected)
    shown = tilde(publish_path())
    if missing:
        print(f"WARN models: no row for selected provider(s): {', '.join(missing)}")
    if not sliced:
        return f"WARN models: nothing to publish to {shown}"
    return f"would publish models to {shown}"
