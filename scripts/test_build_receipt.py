"""Regression fixtures for the documented stale-build failure."""
import os
import tempfile
import unittest
from pathlib import Path
from build_receipt import check, start


class BuildReceiptTests(unittest.TestCase):
    def setUp(self):
        # Keep every fixture in the caller's selected workspace.
        self.temp = tempfile.TemporaryDirectory(prefix='receipt-fixture-', dir=Path.cwd())
        self.root = Path(self.temp.name)
        self.source = self.root/'composition.txt'
        self.output = self.root/'export.txt'
        self.receipt = self.root/'receipt.json'
        self.source.write_text('current scene')
        self.output.write_text('old scene')
        os.utime(self.output, ns=(1, 1))
        self.data = start(self.receipt, [self.source], [self.output])

    def tearDown(self):
        self.temp.cleanup()

    def render(self):
        self.output.write_text(self.source.read_text())
        after = self.data['started_ns'] + 1_000_000
        os.utime(self.output, ns=(after, after))

    def test_fixture_contains_a_real_stale_output(self):
        self.assertLess(self.output.stat().st_mtime_ns, self.data['started_ns'])
        self.assertNotEqual(self.source.read_bytes(), self.output.read_bytes())
        result = check(self.receipt)
        self.assertFalse(result['passed'])
        self.assertTrue(any('Stale artifact' in e for e in result['errors']))

    def test_fresh_output_passes(self):
        self.render()
        self.assertTrue(check(self.receipt)['passed'])

    def test_changed_source_after_render_fails(self):
        self.render()
        self.source.write_text('a newly requested third item')
        self.assertTrue(any('Input changed' in e for e in check(self.receipt)['errors']))

    def test_missing_output_fails(self):
        self.output.unlink()
        self.assertFalse(check(self.receipt)['passed'])

    def test_empty_fresh_output_fails(self):
        self.render()
        self.output.write_bytes(b'')
        self.assertTrue(any('Empty artifact' in e for e in check(self.receipt)['errors']))

    def test_missing_input_fails(self):
        self.render()
        self.source.unlink()
        self.assertFalse(check(self.receipt)['passed'])

    def test_receipt_cannot_overwrite_old_evidence(self):
        with self.assertRaises(ValueError):
            start(self.receipt, [self.source], [self.output])

    def test_original_cannot_be_output(self):
        with self.assertRaises(ValueError):
            start(self.root/'unsafe.json', [self.source], [self.source])


if __name__ == '__main__':
    unittest.main(verbosity=2)
