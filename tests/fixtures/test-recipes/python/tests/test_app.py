import unittest

from app import add, failing


class RecipeTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_failure_switch_is_off(self):
        self.assertFalse(failing(), "RECIPE_FIXTURE_FAIL=1 requested a controlled failure")
