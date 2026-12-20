"""Small dependency-free fixture for the Python check recipe."""
import os


def add(left, right):
    return left + right


def failing():
    return os.environ.get("RECIPE_FIXTURE_FAIL") == "1"
