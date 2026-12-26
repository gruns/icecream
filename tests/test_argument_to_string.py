import unittest

from icecream import argumentToString


class TestArgumentToString(unittest.TestCase):
    def test_registry_and_unregister(self) -> None:
        class Example:
            pass

        @argumentToString.register(Example)
        def format_example(value: Example) -> str:
            return 'custom'

        try:
            self.assertIs(argumentToString.registry[Example], format_example)
            self.assertEqual(argumentToString(Example()), 'custom')
        finally:
            argumentToString.unregister(Example)
        self.assertNotIn(Example, argumentToString.registry)
