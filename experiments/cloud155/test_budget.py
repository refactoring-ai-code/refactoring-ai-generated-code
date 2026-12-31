import unittest

from budget import permitted


class Limits(unittest.TestCase):
    def test_stop_before_transport(self):
        packet = {"max_tokens": 180}
        self.assertTrue(permitted(13700, False, packet))
        for used in (13701, 15000, -1, None, True):
            self.assertFalse(permitted(used, False, packet))
        self.assertFalse(permitted(0, True, packet))
        self.assertFalse(permitted(0, False, {"max_tokens": 181}))
        self.assertFalse(permitted(0, False, dict(packet, content="x" * 1100)))
