#!/usr/bin/env python3
"""Offline regression for guarded, documentation-independent node removal."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('patch_applier', ROOT / 'patches/apply_patches.py')
applier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(applier)


class NodeRemove(unittest.TestCase):
    def test_first_middle_last_and_only_node(self):
        for names in [('remove', 'keep'), ('keep', 'remove', 'end'),
                      ('keep', 'remove'), ('remove',)]:
            data = {n: {'recognition': 'OCR', 'desc': 'source documentation'} for n in names}
            files = {'Sample.json': [json.dumps(data, indent=4), '\n']}
            edit = {'file': 'Sample.json', 'type': 'node_remove', 'node': 'remove',
                    'expected': {'recognition': 'OCR'}}
            self.assertEqual(applier.edit_state(edit, files)[0], 'pending')
            applier.apply_edit(edit, files)
            self.assertEqual(json.loads(files['Sample.json'][0]),
                             {k: v for k, v in data.items() if k != 'remove'})
            self.assertEqual(applier.edit_state(edit, files)[0], 'applied')

    def test_legacy_text_edits_with_satisfied_markers(self):
        patch = {'edits': 'historical documentation', 'applied_markers': [
            {'file': 'Sample.json', 'contains': 'keep'}]}
        files = {'Sample.json': ('{"keep": {}}', '\n')}
        self.assertEqual(applier.patch_state(patch, files)[0], 'applied')

    def test_markers_do_not_skip_pending_removals(self):
        patch = {'edits': [{'file': 'Sample.json', 'type': 'node_remove',
                           'node': 'remove', 'expected': {}}],
                 'applied_markers': [{'file': 'Sample.json', 'contains': 'keep'}]}
        files = {'Sample.json': ('{"keep": {}, "remove": {}}', '\n')}
        self.assertEqual(applier.patch_state(patch, files)[0], 'pending')

    def test_semantic_drift_conflicts(self):
        files = {'Sample.json': ['{"remove": {"recognition": "And"}}', '\n']}
        edit = {'file': 'Sample.json', 'type': 'node_remove', 'node': 'remove',
                'expected': {'recognition': 'OCR'}}
        self.assertEqual(applier.edit_state(edit, files)[0], 'conflict')

    def test_documentation_drift_is_allowed(self):
        files = {'Sample.json': ['{"remove": {"recognition": "OCR", "doc": "changed"}}', '\n']}
        edit = {'file': 'Sample.json', 'type': 'node_remove', 'node': 'remove',
                'expected': {'recognition': 'OCR'}}
        self.assertEqual(applier.edit_state(edit, files)[0], 'pending')


if __name__ == '__main__':
    unittest.main(verbosity=2)
