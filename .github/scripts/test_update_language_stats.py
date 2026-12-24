from collections import Counter
import unittest
from xml.etree import ElementTree as ET
from pathlib import Path

from update_language_stats import (
    collect, render, rows_for, migrate_readme, StatsError, OWNER, PROFILE, NEW_PICTURE
)


def repo(i, name, private=False, fork=False, owner=OWNER):
    return {"id": i, "name": name, "full_name": owner + "/" + name,
            "private": private, "fork": fork, "owner": {"login": owner}}


class StatsTests(unittest.TestCase):
    def get_fake(self, path):
        if path == "/user":
            return {"login": OWNER}
        if path.startswith("/user/repos?"):
            if "page=1&" in path:
                return [repo(1, "public"), repo(2, "private", private=True),
                        repo(3, PROFILE.split("/")[1])] + [
                            repo(i, str(i), fork=True) for i in range(4, 101)]
            if "page=2&" in path:
                return [repo(101, "second-page"), repo(1, "public"),
                        repo(102, "unowned", owner="someone-else")]
        return {
            f"/repos/{OWNER}/public/languages": {"Java": 150, "Kotlin": 50},
            f"/repos/{OWNER}/private/languages": {"Java": 300, "Python": 200},
            f"/repos/{OWNER}/second-page/languages": {"Kotlin": 100},
        }[path]

    def test_collection_pagination_and_exclusions(self):
        self.assertEqual(collect(self.get_fake), Counter(Java=450, Python=200, Kotlin=150))

    def test_reject_public_only(self):
        def get(path):
            if path == "/user":
                return {"login": OWNER}
            if path.startswith("/user/repos?"):
                return [repo(1, "public")]
            return {"Java": 100}
        with self.assertRaisesRegex(StatsError, "No owned"):
            collect(get)

    def test_reject_wrong_user(self):
        with self.assertRaisesRegex(StatsError, "profile owner"):
            collect(lambda _: {"login": "someone-else"})

    def test_chart_xml_and_other_bucket(self):
        totals = Counter({"Java": 200, "Kotlin": 100, 'A&B': 30,
                          **{f"Lang{i}": 1 for i in range(9)}})
        self.assertEqual(sum(n for _, n in rows_for(totals)), sum(totals.values()))
        self.assertEqual(len(rows_for(totals)), 9)
        for dark in (True, False):
            svg = render(totals, dark)
            ET.fromstring(svg)
            self.assertIn("A&amp;B", svg)
            self.assertIn("Other", svg)
            self.assertNotIn(OWNER, svg)
            self.assertIn("Public &amp; private", svg)
        self.assertNotEqual(render(totals), render(totals, True))

    def test_readme_migration_idempotent_and_scoped(self):
        path = Path(__file__).resolve().parents[2] / "README.md"
        before = path.read_text(encoding="utf-8")
        updated = migrate_readme(before)
        self.assertEqual(updated, migrate_readme(updated))
        self.assertIn(NEW_PICTURE, updated)
        self.assertEqual(before.split("### 📊")[0], updated.split("### 📊")[0])
        self.assertEqual(before.split("### 🤝")[1], updated.split("### 🤝")[1])

    def test_readme_missing_section_rejected(self):
        with self.assertRaises(StatsError):
            migrate_readme("unrelated README")


if __name__ == "__main__":
    unittest.main()
