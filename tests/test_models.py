"""Acceptance tests for #72: machine-local cheap/standard/capable model tiers."""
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
        self.assertEqual(data["cursor"]["capable"], "inherit")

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
        self.assertEqual(pub["cursor"]["standard"], "inherit")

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
