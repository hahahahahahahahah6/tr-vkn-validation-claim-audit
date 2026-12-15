import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from tr_vkn_validation_claim_audit.audit import audit, claims, evidence, prose
from tr_vkn_validation_claim_audit.phrases import VKNVALIDATION, NOVKNVALIDATION, GENERIC_NAMES


class AuditTests(unittest.TestCase):
    def test_phrases(self):
        for items, count in ((VKNVALIDATION, 50), (NOVKNVALIDATION, 24), (GENERIC_NAMES, 24)):
            self.assertEqual(len(items), count)
            self.assertEqual(len(set(items)), count)
        for phrase in NOVKNVALIDATION:
            self.assertTrue(any(p in phrase for p in VKNVALIDATION), phrase)
            self.assertEqual(claims(phrase), (False, True))
        for phrase in VKNVALIDATION:
            self.assertEqual(claims(phrase), (True, False), phrase)
        self.assertEqual(claims('Does not validate vkn; verify vkn number.'), (True, True))
        self.assertEqual(claims(prose('```\nvalidate vkn\n```')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.tr.vkn\nstdnum.tr.vkn.validate(x)', 'from stdnum.tr import vkn as card\ncard.is_valid(x)', 'from stdnum.tr.vkn import validate as check\ncheck(x)', 'from custom import is_valid_vkn\nis_valid_vkn(x)', 'obj.check_turkish_tax_number(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.tr.vkn import validate\nvalidate = other\nvalidate(x)', 'from stdnum.tr import vkn\ncard = other\ncard.validate(x)', 'def validate(x): pass\nvalidate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate vkn.\n')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.tr.vkn import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'tr_vkn_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-tr-vkn-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'app.py').write_text('from stdnum.tr.vkn import is_valid\nis_valid(x)\n')
            (root / 'README.md').write_text('It does not validate vkn.\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-tr-vkn-validation-claim-false')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(run(str(root / 'missing')).returncode, 1)

    def test_self_audit_and_text(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'tr_vkn_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_vkn(self):
        from stdnum.tr import vkn
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidChecksum
        for name in ('validate', 'is_valid', 'compact', 'clean', 'calc_check_digit'):
            self.assertTrue(callable(getattr(vkn, name)), name)
        for name in ('format', 'split', 'mask', 'info', 'checksum', 'calc_check_digits', 'get_type', 'get_birth_date'):
            self.assertFalse(hasattr(vkn, name), name)
        for value in ('4540536920', '1234567890', '0000000001', '1111111114', '9999999994', '1000000000'):
            self.assertEqual(vkn.validate(value), value)
            self.assertTrue(vkn.is_valid(value))
        cases = ((InvalidFormat, ('', 'abc', '454 0536920', '454-0536920', '454.0536920')),
                 (InvalidLength, ('454053692', '45405369200')),
                 (InvalidChecksum, ('4540536921', '0000000000', '1111111111')))
        for exception, values in cases:
            for value in values:
                with self.subTest(value=value), self.assertRaises(exception):
                    vkn.validate(value)
                self.assertFalse(vkn.is_valid(value))
        self.assertEqual(vkn.calc_check_digit('4540536920'), '0')
        self.assertEqual(vkn.calc_check_digit(''), '0')
        self.assertEqual(vkn.calc_check_digit('000000000'), '1')
        self.assertEqual(vkn.compact('  4540536920  '), '4540536920')
        self.assertEqual(vkn.validate('  4540536920  '), '4540536920')
        self.assertEqual(vkn.validate('４５４０５３６９２０'), '4540536920')

if __name__ == '__main__':
    unittest.main()
