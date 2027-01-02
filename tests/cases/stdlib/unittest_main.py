"""A unittest file with passing, skipped, failing and broken tests."""
import unittest
from unittest import TestCase, skip
class Stack:
    def __init__(self): self.items = []
    def push(self, x): self.items.append(x)
    def pop(self):
        if not self.items: raise IndexError("pop from empty stack")
        return self.items.pop()
class Base(unittest.TestCase):
    kind = "base"
    @classmethod
    def setUpClass(cls): print("class up", cls.__name__)
    def setUp(self):
        self.s = Stack(); self.addCleanup(print, "clean")
    def tearDown(self): print("down")
    def test_shared(self): self.assertTrue(self.kind)
class TestStack(Base):
    kind = "stack"
    def test_push_pop(self):
        """Pushing then popping"""
        self.s.push(1); self.s.push(2)
        self.assertEqual(self.s.pop(), 2); self.assertListEqual(self.s.items, [1]); self.assertIn(1, self.s.items)
    def test_empty(self):
        with self.assertRaises(IndexError) as cm: self.s.pop()
        self.assertIn("empty", str(cm.exception)); self.assertRaises(IndexError, self.s.pop)
        with self.assertRaisesRegex(ValueError, "invalid literal"): int("x")
    def test_fails(self): self.s.push(3); self.assertEqual(self.s.pop(), 4, "three is not four")
    def test_breaks(self): raise KeyError("oops")
    def test_subs(self):
        for i in range(4):
            with self.subTest(i=i): self.assertLess(i, 2)
    @unittest.expectedFailure
    def test_known_bug(self): self.assertEqual(1, 2)
    @skip("not today")
    def test_later(self): self.fail("never")
    @unittest.skipIf(1 + 1 == 2, "maths works")
    def test_if(self): pass
    def test_maths(self):
        self.assertAlmostEqual(0.1 + 0.2, 0.3); self.assertGreaterEqual(3, 3); self.assertIsNone(None); self.assertIsInstance(3, int)
        self.assertCountEqual([1, 2, 2], [2, 1, 2]); self.assertRegex("abc", "b"); self.assertNotEqual(1, 2); self.assertDictEqual({"a": 1}, {"a": 1})
    def test_not_raised(self):
        with self.assertRaises(ValueError): pass
@unittest.skip("whole class")
class TestOff(TestCase):
    def test_x(self): pass
if __name__ == "__main__":
    unittest.main()
