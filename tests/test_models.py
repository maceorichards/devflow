"""Acceptance tests for #72 (machine-local cheap/standard/capable model tiers) and #74 (per-provider effort)."""
import json
import os
import unittest

from tests.harness import REAL_ROOT, SyncSandbox

ROOT = REAL_ROOT
TIERS = ("cheap", "standard", "capable")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write_local(sb, table):
    path = os.path.join(sb.repo, "models.local.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(table, f, indent=2)
        f.write("\n")
    return path


def published(sb, xdg=None):
    if xdg:
        return os.path.join(xdg, "devflow", "models.json")
    return os.path.join(sb.home, ".config", "devflow", "models.json")


class ModelsPublishTest(unittest.TestCase):
    def setUp(self):
        self.sb = SyncSandbox()
        self.addCleanup(self.sb.close)

    def test_sync_without_clone_file_does_not_publish(self):
        r = self.sb.run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(published(self.sb)))

    def test_sync_publishes_selected_provider_rows_only(self):
        self.sb.write_local(["cursor"])
        write_local(self.sb, {
            "cursor": {"cheap": "inherit", "standard": "inherit", "capable": "inherit"},
            "claude": {"cheap": "haiku", "standard": "sonnet", "capable": "opus"},
        })
        r = self.sb.run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(published(self.sb), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(list(data), ["cursor"])
        self.assertEqual(data["cursor"]["capable"], {"model": "inherit"})

    def test_sync_honors_xdg_config_home(self):
        xdg = os.path.join(self.sb.home, "xdg-config")
        write_local(self.sb, {
            "claude": {"cheap": "haiku", "standard": "sonnet", "capable": "opus"},
        })
        r = self.sb.run(env={"XDG_CONFIG_HOME": xdg})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(published(self.sb, xdg=xdg)))
        self.assertFalse(os.path.exists(published(self.sb)))

    def test_sync_without_xdg_uses_home_config(self):
        write_local(self.sb, {
            "claude": {"cheap": "haiku", "standard": "sonnet", "capable": "opus"},
        })
        r = self.sb.run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(published(self.sb)))

    def test_dry_run_does_not_write_published_file(self):
        write_local(self.sb, {
            "claude": {"cheap": "haiku", "standard": "sonnet", "capable": "opus"},
        })
        r = self.sb.run("--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("would publish models", r.stdout)
        self.assertFalse(os.path.exists(published(self.sb)))

    def test_invalid_clone_file_fails_sync(self):
        write_local(self.sb, {"claude": {"cheap": "haiku"}})
        r = self.sb.run()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("missing", (r.stdout + r.stderr).lower())


class ModelsCommandTest(unittest.TestCase):
    def setUp(self):
        self.sb = SyncSandbox()
        self.addCleanup(self.sb.close)
        self.sb.write_local(["cursor"])

    def test_models_command_writes_clone_file_and_publishes(self):
        r = self.sb.run("models", input="\n\n\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        local = os.path.join(self.sb.repo, "models.local.json")
        self.assertTrue(os.path.isfile(local))
        with open(local, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["cursor"], {t: "inherit" for t in TIERS})
        with open(published(self.sb), encoding="utf-8") as f:
            pub = json.load(f)
        self.assertEqual(pub["cursor"]["standard"], {"model": "inherit"})

    def test_models_command_keeps_typed_slugs(self):
        r = self.sb.run("models", input="fast\nmid\nhigh\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.sb.repo, "models.local.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["cursor"], {"cheap": "fast", "standard": "mid", "capable": "high"})

    def test_models_dry_run_writes_nothing(self):
        r = self.sb.run("models", "--dry-run", input="\n\n\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.sb.repo, "models.local.json")))
        self.assertFalse(os.path.exists(published(self.sb)))

    def test_models_local_json_is_gitignored(self):
        import subprocess
        r = subprocess.run(["git", "check-ignore", "-q", "models.local.json"], cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stderr)


def read_published(sb):
    with open(published(sb), encoding="utf-8") as f:
        return json.load(f)


class ModelsEffortTest(unittest.TestCase):
    """#74: a tier is a model plus an optional effort, handled per provider."""

    def setUp(self):
        self.sb = SyncSandbox()
        self.addCleanup(self.sb.close)

    def sync_with(self, providers, table):
        self.sb.write_local(providers)
        local = write_local(self.sb, table)
        return self.sb.run(), local

    def test_claude_object_tiers_publish_model_and_effort(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": {"model": "sonnet", "effort": "high"},
            "standard": {"model": "opus", "effort": "high"},
            "capable": {"model": "opus", "effort": "xhigh"},
        }})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(read_published(self.sb)["claude"], {
            "cheap": {"model": "sonnet", "effort": "high"},
            "standard": {"model": "opus", "effort": "high"},
            "capable": {"model": "opus", "effort": "xhigh"},
        })

    def test_plain_strings_publish_as_model_only_objects(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": "haiku", "standard": "sonnet", "capable": "opus"}})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(read_published(self.sb)["claude"], {
            "cheap": {"model": "haiku"}, "standard": {"model": "sonnet"}, "capable": {"model": "opus"}})

    def test_mixed_strings_and_objects_and_effort_is_optional(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": "haiku", "standard": {"model": "sonnet"}, "capable": {"model": "opus", "effort": "max"}}})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        pub = read_published(self.sb)["claude"]
        self.assertEqual(pub["standard"], {"model": "sonnet"})
        self.assertEqual(pub["capable"], {"model": "opus", "effort": "max"})

    def test_inherit_may_carry_an_effort(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": "haiku", "standard": "sonnet", "capable": {"model": "inherit", "effort": "xhigh"}}})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(read_published(self.sb)["claude"]["capable"], {"model": "inherit", "effort": "xhigh"})

    def test_clone_file_is_left_as_written(self):
        table = {"claude": {"cheap": "haiku", "standard": {"model": "sonnet"},
                            "capable": {"model": "opus", "effort": "xhigh"}}}
        r, local = self.sync_with(["claude"], table)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(local, encoding="utf-8") as f:
            self.assertEqual(json.load(f), table)

    def test_codex_accepts_its_own_effort_values(self):
        r, _ = self.sync_with(["codex"], {"codex": {
            "cheap": {"model": "m1", "effort": "low"},
            "standard": {"model": "m2", "effort": "medium"},
            "capable": {"model": "m3", "effort": "ultra"}}})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(read_published(self.sb)["codex"]["capable"], {"model": "m3", "effort": "ultra"})

    def test_unknown_effort_value_fails_sync_naming_allowed_values(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": "haiku", "standard": "sonnet", "capable": {"model": "opus", "effort": "extra-high"}}})
        self.assertNotEqual(r.returncode, 0)
        out = r.stdout + r.stderr
        self.assertIn("extra-high", out)
        self.assertIn("xhigh", out)
        self.assertFalse(os.path.exists(published(self.sb)))

    def test_claude_rejects_codex_only_effort(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": "haiku", "standard": "sonnet", "capable": {"model": "opus", "effort": "ultra"}}})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ultra", r.stdout + r.stderr)

    def test_cursor_rejects_effort_key_and_points_at_combined_slug(self):
        r, _ = self.sync_with(["cursor"], {"cursor": {
            "cheap": "inherit", "standard": "inherit", "capable": {"model": "claude-opus-5", "effort": "high"}}})
        self.assertNotEqual(r.returncode, 0)
        out = (r.stdout + r.stderr).lower()
        self.assertIn("cursor", out)
        self.assertIn("effort", out)
        self.assertIn("model name", out)

    def test_cursor_combined_slugs_pass_through_unparsed(self):
        r, _ = self.sync_with(["cursor"], {"cursor": {
            "cheap": "grok-4.7-xhigh-fast",
            "standard": {"model": "claude-opus-5[effort=high]"},
            "capable": "claude-opus-5[effort=xhigh,fast=true]"}})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        pub = read_published(self.sb)["cursor"]
        self.assertEqual(pub["cheap"], {"model": "grok-4.7-xhigh-fast"})
        self.assertEqual(pub["capable"], {"model": "claude-opus-5[effort=xhigh,fast=true]"})

    def test_gemini_rejects_effort_key_and_points_at_thinking_settings(self):
        r, _ = self.sync_with(["gemini"], {"gemini": {
            "cheap": "inherit", "standard": "inherit", "capable": {"model": "inherit", "effort": "high"}}})
        self.assertNotEqual(r.returncode, 0)
        out = r.stdout + r.stderr
        self.assertIn("gemini", out.lower())
        self.assertIn("thinkingLevel", out)

    def test_rejects_unknown_tier_object_keys(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": "haiku", "standard": "sonnet", "capable": {"model": "opus", "temperature": 1}}})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("temperature", r.stdout + r.stderr)

    def test_rejects_object_without_model(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": "haiku", "standard": "sonnet", "capable": {"effort": "high"}}})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("model", (r.stdout + r.stderr).lower())

    def test_rejects_non_string_effort(self):
        r, _ = self.sync_with(["claude"], {"claude": {
            "cheap": "haiku", "standard": "sonnet", "capable": {"model": "opus", "effort": 3}}})
        self.assertNotEqual(r.returncode, 0)

    def test_invalid_effort_in_unselected_provider_row_still_fails(self):
        r, _ = self.sync_with(["claude"], {
            "claude": {"cheap": "haiku", "standard": "sonnet", "capable": "opus"},
            "cursor": {"cheap": "a", "standard": "b", "capable": {"model": "c", "effort": "high"}}})
        self.assertNotEqual(r.returncode, 0)


class ModelsEffortCommandTest(unittest.TestCase):
    """#74: `./sync.sh models` asks for effort only where the provider takes it separately."""

    def setUp(self):
        self.sb = SyncSandbox()
        self.addCleanup(self.sb.close)

    def local(self):
        with open(os.path.join(self.sb.repo, "models.local.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_claude_prompts_model_then_effort_per_tier(self):
        self.sb.write_local(["claude"])
        r = self.sb.run("models", input="sonnet\nhigh\nopus\nhigh\nopus\nxhigh\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("effort", r.stdout)
        self.assertIn("xhigh", r.stdout)  # allowed values are listed
        self.assertEqual(self.local()["claude"], {
            "cheap": {"model": "sonnet", "effort": "high"},
            "standard": {"model": "opus", "effort": "high"},
            "capable": {"model": "opus", "effort": "xhigh"}})
        self.assertEqual(read_published(self.sb)["claude"]["capable"], {"model": "opus", "effort": "xhigh"})

    def test_claude_enter_on_effort_keeps_none_and_writes_plain_string(self):
        self.sb.write_local(["claude"])
        r = self.sb.run("models", input="sonnet\n\nopus\n\nopus\n\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.local()["claude"], {"cheap": "sonnet", "standard": "opus", "capable": "opus"})

    def test_claude_enter_keeps_existing_effort(self):
        self.sb.write_local(["claude"])
        write_local(self.sb, {"claude": {
            "cheap": {"model": "sonnet", "effort": "high"}, "standard": "opus",
            "capable": {"model": "opus", "effort": "xhigh"}}})
        r = self.sb.run("models", input="\n\n\n\n\n\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.local()["claude"], {
            "cheap": {"model": "sonnet", "effort": "high"}, "standard": "opus",
            "capable": {"model": "opus", "effort": "xhigh"}})

    def test_claude_none_clears_an_existing_effort(self):
        self.sb.write_local(["claude"])
        write_local(self.sb, {"claude": {
            "cheap": {"model": "sonnet", "effort": "high"}, "standard": "opus", "capable": "opus"}})
        r = self.sb.run("models", input="\nnone\n\n\n\n\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.local()["claude"]["cheap"], "sonnet")

    def test_claude_invalid_effort_answer_fails_and_writes_nothing(self):
        self.sb.write_local(["claude"])
        r = self.sb.run("models", input="sonnet\nsuper\nopus\n\nopus\n\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("super", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.sb.repo, "models.local.json")))

    def test_cursor_and_gemini_get_no_effort_prompt(self):
        for provider in ("cursor", "gemini"):
            with self.subTest(provider=provider), SyncSandbox() as sb:
                sb.write_local([provider])
                r = sb.run("models", input="a\nb\nc\n")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn("effort [", r.stdout)
                with open(os.path.join(sb.repo, "models.local.json"), encoding="utf-8") as f:
                    self.assertEqual(json.load(f)[provider], {"cheap": "a", "standard": "b", "capable": "c"})


class ModelsUninstallTest(unittest.TestCase):
    def test_uninstall_removes_published_file_and_keeps_clone_file(self):
        with SyncSandbox() as sb:
            write_local(sb, {
                "claude": {"cheap": "haiku", "standard": "sonnet", "capable": "opus"},
            })
            r = sb.run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(os.path.isfile(published(sb)))
            r = sb.run("uninstall")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(os.path.exists(published(sb)))
            self.assertTrue(os.path.isfile(os.path.join(sb.repo, "models.local.json")))


class ModelsSkillDocsTest(unittest.TestCase):
    def test_model_tiers_skill_is_owned_and_in_manifest(self):
        with open(os.path.join(ROOT, "manifest.json"), encoding="utf-8") as f:
            names = {s["name"]: s for s in json.load(f)["skills"]}
        self.assertIn("model-tiers", names)
        self.assertEqual(names["model-tiers"]["source"], "owned")
        text = read(os.path.join(ROOT, "owned", "model-tiers", "SKILL.md"))
        for s in ("cheap", "standard", "capable", "inherit", "./sync.sh models"):
            with self.subTest(s=s):
                self.assertIn(s, text)

    def test_model_tiers_skill_has_per_provider_dispatch_rules(self):
        text = read(os.path.join(ROOT, "owned", "model-tiers", "SKILL.md"))
        for s in ("effort", "Claude", "Codex", "Cursor", "Gemini", "pass no model", "thinkingLevel"):
            with self.subTest(s=s):
                self.assertIn(s, text)

    def test_docs_describe_effort(self):
        readme = read(os.path.join(ROOT, "README.md"))
        self.assertIn('"effort"', readme)
        design = read(os.path.join(ROOT, "DESIGN.md"))
        section = design.split("## 17.", 1)[1]
        self.assertIn("effort", section)
        self.assertNotIn("reasoning-effort fields in this pass", section)
        glossary = read(os.path.join(ROOT, "docs", "GLOSSARY.md"))
        entry = glossary.split("**Model tier**:", 1)[1].split("\n\n", 1)[0]
        self.assertIn("effort", entry)

    def test_dispatch_skills_name_model_tiers(self):
        paths = [
            os.path.join(ROOT, "owned", "tdd", "SKILL.md"),
            os.path.join(ROOT, "owned", "align", "SKILL.md"),
            os.path.join(ROOT, "owned", "align", "AUTO.md"),
            os.path.join(ROOT, "owned", "dev-single", "SKILL.md"),
            os.path.join(ROOT, "owned", "dev-multi", "SKILL.md"),
            os.path.join(ROOT, "global", "claude-md-section.md"),
        ]
        for path in paths:
            with self.subTest(path=os.path.relpath(path, ROOT)):
                self.assertIn("model-tiers", read(path))

    def test_patched_dispatch_skills_name_a_tier(self):
        with SyncSandbox() as sb:
            r = sb.run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            skills = sb.home_path("~/.claude/skills")
            checks = {
                "implement-spec": ("capable", "standard", "model-tiers"),
                "spec-review": ("capable", "model-tiers"),
                "requesting-code-review": ("capable", "model-tiers"),
                "subagent-driven-development": ("cheap", "standard", "capable", "model-tiers"),
            }
            for name, needles in checks.items():
                text = read(os.path.join(skills, name, "SKILL.md"))
                for needle in needles:
                    with self.subTest(skill=name, needle=needle):
                        self.assertIn(needle, text)

    def test_docs_mention_models_command_and_design_entry(self):
        readme = read(os.path.join(ROOT, "README.md"))
        self.assertIn("./sync.sh models", readme)
        self.assertIn("models.local.json", readme)
        skills = read(os.path.join(ROOT, "SKILLS.md"))
        self.assertIn("`model-tiers`", skills)
        design = read(os.path.join(ROOT, "DESIGN.md"))
        self.assertIn("## 17.", design)
        glossary = read(os.path.join(ROOT, "docs", "GLOSSARY.md"))
        self.assertIn("**Model tier**:", glossary)
