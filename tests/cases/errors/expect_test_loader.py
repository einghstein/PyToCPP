# expect-error: use unittest\.main
import unittest


class T(unittest.TestCase):
    def test_a(self):
        self.assertTrue(True)


unittest.TextTestRunner().run(unittest.TestLoader().loadTestsFromTestCase(T))
