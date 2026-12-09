import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from auditor.smartbugs_findings import adapt, PILOT, AUDIT, SOLIDIFI
from auditor.finding_records import canonical, identity
from triage.baselines import load_package


def _missing_pilot_data():
    """Local, uncommitted pilot outputs these tests read (artifacts/ is gitignored)."""
    need = [Path(PILOT) / "manifest.json", Path(AUDIT), Path(SOLIDIFI)]
    return [p.as_posix() for p in need if not p.exists()]


class SmartBugsIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        missing = _missing_pilot_data()
        if missing:
            raise unittest.SkipTest("local SmartBugs pilot data not present (gitignored artifacts/); missing: "
                                    + ", ".join(missing) + ". Run the scanner pilot first to enable these tests.")
        cls.result = adapt(PILOT, AUDIT)

    def test_all_observations_and_profiles(self):
        sources, builds, findings, mappings, _ = self.result
        self.assertEqual((len(sources),len(builds),len(mappings)),(75,75,1043))
        self.assertEqual(sum(len(f["scanner"]) for f in findings.values()),1043)
        self.assertGreater(len({b["compiler_version"] for b in builds.values()}),1)

    def test_024_and_evm_settings(self):
        builds = list(self.result[1].values())
        p = [b for b in builds if b["distribution_version"]=="0.4.24+commit.e67f0147"]
        self.assertEqual(len(p),13)
        self.assertTrue(all("6ae8fb59" in b["compiler_version"] for b in p))
        defaults=[b for b in builds if b["settings"]["evm_selection"]=="compiler-default"]
        self.assertTrue(defaults)
        self.assertTrue(all(b["settings"]["effective_evm"] is None for b in defaults))
        self.assertTrue(any(b["settings"]["effective_evm"]=="byzantium" for b in builds))

    def test_repeatability(self):
        self.assertEqual(canonical(self.result[:4]),canonical(adapt(PILOT,AUDIT)[:4]))

    def test_missing_changed_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"audit.json"
            with self.assertRaises(OSError):
                adapt(PILOT,p)
            p.write_text("{}")
            with self.assertRaises(ValueError):
                adapt(PILOT,p)

    def test_export_package_relocation_and_legacy(self):
        import shutil
        original=Path("artifacts/m2-curated-ids-02/finding_records")
        pool,h,_=load_package(original)
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"relocated"
            shutil.copytree(original,target)
            other,h2,_=load_package(target)
            self.assertEqual((set(pool),h),(set(other),h2))
        old,_,_=load_package(SOLIDIFI)
        self.assertEqual(sum(len(x["observations"]) for x in old.values()),3212)
