# -*- coding: utf-8 -*-

#
# IceCream - Never use print() to debug again
#
# Ansgar Grunseid
# grunseid.com
# grunseid@gmail.com
#
# License: MIT
#

import builtins
import unittest

import icecream
from tests.test_icecream import (
    disable_coloring, capture_standard_streams, parse_output_into_pairs)

from tests.install_test_import import runMe


class TestIceCreamInstall(unittest.TestCase):
    def test_install(self):
        icecream.install()
        with disable_coloring(), capture_standard_streams() as (out, err):
            runMe()
        assert parse_output_into_pairs(out, err, 1)[0][0] == ('x', '3')
        icecream.uninstall()  # Clean up builtins.

    def test_uninstall(self):
        try:
            icecream.uninstall()
        except AttributeError:  # Already uninstalled.
            pass

        # NameError: global name 'ic' is not defined.
        with self.assertRaises(NameError):
            runMe()

    def test_uninstall_restores_shadowed_builtin(self):
        original = builtins.breakpoint
        self.addCleanup(setattr, builtins, 'breakpoint', original)
        icecream.install('breakpoint')
        self.assertIs(builtins.breakpoint, icecream.ic)
        icecream.uninstall('breakpoint')
        self.assertIs(builtins.breakpoint, original)

    def test_uninstall_does_not_copy_inherited_attributes(self):
        # The module inherits __repr__, but it isn't a built-in name.
        self.assertNotIn('__repr__', vars(builtins))
        self.addCleanup(vars(builtins).pop, '__repr__', None)
        icecream.install('__repr__')
        icecream.uninstall('__repr__')
        self.assertNotIn('__repr__', vars(builtins))

    def test_reinstall_preserves_original_binding(self):
        name = '_icecream_test_alias'
        self.addCleanup(vars(builtins).pop, name, None)
        setattr(builtins, name, None)
        icecream.install(name)
        other = icecream.IceCreamDebugger()
        icecream.install(name, configured_ic=other)
        self.assertIs(getattr(builtins, name), other)
        icecream.uninstall(name)
        self.assertIsNone(getattr(builtins, name))

    def test_uninstall_leaves_replacement_alone(self):
        name = '_icecream_test_alias'
        self.addCleanup(vars(builtins).pop, name, None)
        icecream.install(name)
        replacement = icecream.IceCreamDebugger()
        setattr(builtins, name, replacement)
        icecream.uninstall(name)
        self.assertIs(getattr(builtins, name), replacement)

    def test_reinstall_after_external_replacement(self):
        name = '_icecream_test_alias'
        self.addCleanup(vars(builtins).pop, name, None)
        icecream.install(name)
        replacement = object()
        setattr(builtins, name, replacement)
        icecream.install(name)
        icecream.uninstall(name)
        self.assertIs(getattr(builtins, name), replacement)

    def test_uninstall_without_install(self):
        name = '_icecream_test_alias'
        self.addCleanup(vars(builtins).pop, name, None)
        with self.assertRaises(AttributeError):
            icecream.uninstall(name)
        existing = object()
        setattr(builtins, name, existing)
        icecream.uninstall(name)
        self.assertIs(getattr(builtins, name), existing)
