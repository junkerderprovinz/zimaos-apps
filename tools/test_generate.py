import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import generate


class ScopedCheck(unittest.TestCase):
    """A pull request's check looks only at the apps its changed files belong to."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "store"
        self.feed = Path(tmp.name) / "feed"
        apps = {"alpha": {"category": "Files"}, "beta": {"category": "Files"}}
        self.write(self.root / "apps.json", json.dumps(apps))
        self.write(self.root / "README.md", "readme\n")
        for app in apps:
            name = app.capitalize()
            for base in (self.root, self.feed):
                self.write(base / ".github" / "readme-icons" / f"{app}.png", app)
            self.write(self.feed / app / f"{app}.xml", f"<Container><Name>{name}</Name></Container>")
            self.write(self.feed / app / "icon.png", app)
            self.write(self.root / "Apps" / name / "icon.png", app)
            self.write(self.root / "Apps" / name / "docker-compose.yml", "version: 1\n")
        self.versions = {"alpha": "1", "beta": "1"}
        self.built = []

    @staticmethod
    def write(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def build(self, feed, gen_compose, app, overrides):
        self.built.append(app)
        return app.capitalize(), f"version: {self.versions[app]}\n"

    def check(self, *changed):
        with mock.patch.object(generate, "ROOT", self.root), \
                mock.patch.object(generate, "load_gen_compose"), \
                mock.patch.object(generate, "build", self.build), \
                mock.patch.object(generate, "readme", lambda current, feed, apps: current), \
                contextlib.redirect_stderr(io.StringIO()):
            return generate.main([str(self.feed), "--check", "--changed", *changed])

    def test_drift_in_another_app_passes(self):
        self.versions["beta"] = "2"
        self.assertEqual(self.check("Apps/Alpha/docker-compose.yml"), 0)
        self.assertEqual(self.built, ["alpha"])

    def test_drift_in_the_changed_app_fails(self):
        self.versions["alpha"] = "2"
        self.assertEqual(self.check(".github/readme-icons/alpha.png"), 1)

    def test_a_changed_generator_checks_every_app(self):
        self.versions["beta"] = "2"
        self.assertEqual(self.check("tools/generate.py"), 1)
        self.assertEqual(self.built, ["alpha", "beta"])

    def test_files_outside_the_store_check_nothing(self):
        self.versions["beta"] = "2"
        self.assertEqual(self.check(".github/workflows/style.yml", "store-config.json"), 0)
        self.assertEqual(self.built, [])

    def test_a_leftover_folder_checks_every_app(self):
        self.write(self.root / "Apps" / "Gone" / "icon.png", "gone")
        self.assertEqual(self.check("Apps/Gone/icon.png"), 1)


if __name__ == "__main__":
    unittest.main()
