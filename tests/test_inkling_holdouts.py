"""Freeze gates only; no subject inference or pilot."""
import copy
import json
import unittest

from comparison import inkling_holdouts as run, tuning


class HoldoutTests(unittest.TestCase):
    def test_byte_preserving_single_entry(self):
        before = b'{\n  "other": { "untouched": true },\n  "inkling-2-mini": {"old": 1},\n  "last": [ 2, 3 ]\n}\n'
        after = run.replace_entry(before, {'status': 'frozen', 'candidate': 6})
        self.assertEqual(after.split(b'  "inkling-2-mini": ')[0],
                         before.split(b'  "inkling-2-mini": ')[0])
        self.assertEqual(after.split(b',\n  "last"')[1], before.split(b',\n  "last"')[1])
        self.assertEqual(json.loads(after)[run.MODEL]['candidate'], 6)

    def test_all_four_pass_and_thinking_and_context_required(self):
        rows = [dict(cell=cell, candidate=6, holdout=True, model=run.MODEL, outcome='pass')
                for cell in tuning.CELLS]
        thinking = [dict(thinking_chars=1, valid=True) for _ in rows]
        ps = {'models': [dict(model=run.MODEL + ':latest', context_length=65536)]}
        self.assertTrue(run.verified(rows, thinking, ps))
        self.assertFalse(run.verified(rows[:-1], thinking[:-1], ps))
        for index in range(4):
            failed = copy.deepcopy(rows)
            failed[index]['outcome'] = 'model_failure'
            self.assertFalse(run.verified(failed, thinking, ps))
            silent = copy.deepcopy(thinking)
            silent[index]['thinking_chars'] = 0
            self.assertFalse(run.verified(rows, silent, ps))
            invalid = copy.deepcopy(thinking)
            invalid[index]['valid'] = False
            self.assertFalse(run.verified(rows, invalid, ps))
        self.assertFalse(run.verified(rows, thinking, {'models': []}))
        self.assertFalse(run.verified(rows, thinking, {'models': [
            dict(model=run.MODEL, context_length=80912)]}))


if __name__ == '__main__':
    unittest.main()
