"""Minimal counterexample extracted from the four-prompt configuration study."""
import unittest


def passes(exclude, histories):
    for history in histories:
        recent = history[max(0, len(history) - exclude):]
        allowed = [x for x in 'ABCDEF' if x not in recent]
        reachable = {allowed[int(((i + .5)/60)*len(allowed))] for i in range(60)}
        if reachable != set('ABCDEF') - set(history[-3:]):
            return False
    return True


class RotationControl(unittest.TestCase):
    def test_over_exclusion(self):
        old = [n for n in range(6) if passes(n, ['ABC'])]
        new = [n for n in range(6) if passes(n, ['', 'ABC', 'ABCDE'])]
        self.assertEqual(old, [3,4,5])
        self.assertEqual(new, [3])
