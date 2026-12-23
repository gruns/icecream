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
import functools
import importlib
import re
import sys
import time
import unittest
import warnings

from io import StringIO
from contextlib import contextmanager
from os.path import basename, splitext, realpath

import icecream
from icecream import ic, argumentToString, stderr_print
from icecream import NO_SOURCE_AVAILABLE_WARNING_MESSAGE
from icecream.icecream import has_non_ascii_chars

TEST_PAIR_DELIMITER = '| '
TIMER_DURATION_RE_DECORATOR = r'\d+\.\d{2}(ns|us|ms|s)'
TIMER_DURATION_RE_CONTEXT_MANAGER = r'(\d+\.\d{2})(ns|us|ms|s)'
MY_FILENAME = basename(__file__)
MY_FILEPATH = realpath(__file__)


a = 1
b = 2
c = 3


def noop(*args, **kwargs):  # type: ignore
    return


@ic.timer
def noop_with_time_decorator(*args, **kwargs):  # type: ignore
    return


@ic.timer
def raise_value_error():
    raise ValueError('test error')


def has_ansi_escape_codes(s: str) -> bool:
    # oversimplified, but ¯\_(ツ)_/¯. TODO(grun): Test with regex.
    return '\x1b[' in s


class FakeTeletypeBuffer(StringIO):
    """
    Extend StringIO to act like a TTY so ANSI control codes aren't stripped
    when wrapped with colorama's wrap_stream().
    """
    def isatty(self) -> bool:
        return True


@contextmanager
def disable_coloring():
    originalOutputFunction = ic.outputFunction

    ic.configureOutput(outputFunction=stderr_print)
    yield
    ic.configureOutput(outputFunction=originalOutputFunction)


@contextmanager
def configure_icecream_output(prefix=None, outputFunction=None,
                            argToStringFunction=None, includeContext=None,
                            contextAbsPath=None):
    oldPrefix = ic.prefix
    oldOutputFunction = ic.outputFunction
    oldArgToStringFunction = ic.argToStringFunction
    oldIncludeContext = ic.includeContext
    oldContextAbsPath = ic.contextAbsPath

    if prefix:
        ic.configureOutput(prefix=prefix)
    if outputFunction:
        ic.configureOutput(outputFunction=outputFunction)
    if argToStringFunction:
        ic.configureOutput(argToStringFunction=argToStringFunction)
    if includeContext:
        ic.configureOutput(includeContext=includeContext)
    if contextAbsPath:
        ic.configureOutput(contextAbsPath=contextAbsPath)

    yield

    ic.configureOutput(
        oldPrefix, oldOutputFunction, oldArgToStringFunction,
        oldIncludeContext, oldContextAbsPath)


@contextmanager
def capture_standard_streams():
    realStdout = sys.stdout
    realStderr = sys.stderr
    newStdout = FakeTeletypeBuffer()
    newStderr = FakeTeletypeBuffer()
    try:
        sys.stdout = newStdout
        sys.stderr = newStderr
        yield newStdout, newStderr
    finally:
        sys.stdout = realStdout
        sys.stderr = realStderr


def strip_prefix(line):
    if line.startswith(ic.prefix):
        line = line.strip()[len(ic.prefix):]
    return line


def line_is_context_and_time(line):
    line = strip_prefix(line)  # ic| f.py:33 in foo() at 08:08:51.389
    context, time = line.split(' at ')

    return (
        line_is_context(context) and
        len(time.split(':')) == 3 and
        len(time.split('.')) == 2)


def line_is_context(line):
    line = strip_prefix(line)  # ic| f.py:33 in foo()
    sourceLocation, function = line.split(' in ')  # f.py:33 in foo()
    filename, lineNumber = sourceLocation.split(':')  # f.py:33
    name, ext = splitext(filename)

    return (
        int(lineNumber) > 0 and
        ext in ['.py', '.pyc', '.pyo'] and
        name == splitext(MY_FILENAME)[0] and
        (function == '<module>' or function.endswith('()')))

def line_is_abs_path_context(line):
    line = strip_prefix(line)  # ic| /absolute/path/to/f.py:33 in foo()
    sourceLocation, function = line.split(' in ')  # /absolute/path/to/f.py:33 in foo()
    filepath, lineNumber = sourceLocation.split(':')  # /absolute/path/to/f.py:33
    path, ext = splitext(filepath)

    return (
        int(lineNumber) > 0 and
        ext in ['.py', '.pyc', '.pyo'] and
        path == splitext(MY_FILEPATH)[0] and
        (function == '<module>' or function.endswith('()')))

def line_after_context(line, prefix):
    if line.startswith(prefix):
        line = line[len(prefix):]

    toks = line.split(' in ', 1)
    if len(toks) == 2:
        rest = toks[1].split(' ')
        line = ' '.join(rest[1:])

    return line

def parse_output_into_pairs(out, err, assert_num_lines,
                            prefix=icecream.DEFAULT_PREFIX):
    if isinstance(out, StringIO):
        out = out.getvalue()
    if isinstance(err, StringIO):
        err = err.getvalue()

    assert not out

    lines = err.splitlines()
    if assert_num_lines:
        assert len(lines) == assert_num_lines

    line_pairs = []
    for line in lines:
        line = line_after_context(line, prefix)

        if not line:
            line_pairs.append([])
            continue

        pairStrs = line.split(TEST_PAIR_DELIMITER)
        pairs = [tuple(s.split(':', 1)) for s in pairStrs]
        # Indented line of a multiline value.
        if len(pairs[0]) == 1 and line.startswith(' '):
            arg, value = line_pairs[-1][-1]
            looksLikeAString = value[0] in ["'", '"']
            prefix = ((arg + ': ' if arg is not None else '')  # A multiline value
                      + (' ' if looksLikeAString else ''))
            dedented = line[len(ic.prefix) + len(prefix):]
            line_pairs[-1][-1] = (arg, value + '\n' + dedented)
        else:
            items = [
                (None, p[0].strip()) if len(p) == 1  # A value, like ic(3).
                else (p[0].strip(), p[1].strip())  # A variable, like ic(a).
                for p in pairs]
            line_pairs.append(items)

    return line_pairs


class TestIceCream(unittest.TestCase):
    def setUp(self):
        ic._pairDelimiter = TEST_PAIR_DELIMITER

    def test_metadata(self):
        def is_non_empty_string(s):
            return isinstance(s, str) and s
        assert is_non_empty_string(icecream.__title__)
        assert is_non_empty_string(icecream.__version__)
        assert is_non_empty_string(icecream.__license__)
        assert is_non_empty_string(icecream.__author__)
        assert is_non_empty_string(icecream.__contact__)
        assert is_non_empty_string(icecream.__description__)
        assert is_non_empty_string(icecream.__url__)

    def test_reload_package(self):
        self.assertIs(importlib.reload(icecream), icecream)
        self.assertEqual(icecream.__name__, 'icecream')
        self.assertIs(icecream.ic, ic)

    def test_without_args(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic()
        assert line_is_context_and_time(err.getvalue())

    def test_as_argument(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            noop(ic(a), ic(b))
        pairs = parse_output_into_pairs(out, err, 2)
        assert pairs[0][0] == ('a', '1') and pairs[1][0] == ('b', '2')

        with disable_coloring(), capture_standard_streams() as (out, err):
            dic = {1: ic(a)}  # noqa
            lst = [ic(b), ic()]  # noqa
        pairs = parse_output_into_pairs(out, err, 3)
        assert pairs[0][0] == ('a', '1')
        assert pairs[1][0] == ('b', '2')
        assert line_is_context_and_time(err.getvalue().splitlines()[-1])

    def test_single_argument(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(a)
        assert parse_output_into_pairs(out, err, 1)[0][0] == ('a', '1')

    def test_multiple_arguments(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(a, b)
        pairs = parse_output_into_pairs(out, err, 1)[0]
        assert pairs == [('a', '1'), ('b', '2')]

    def test_nested_multiline(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(
                )
        assert line_is_context_and_time(err.getvalue())

        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(a,
               'foo')
        pairs = parse_output_into_pairs(out, err, 1)[0]
        assert pairs == [('a',  '1'), (None, "'foo'")]

        with disable_coloring(), capture_standard_streams() as (out, err):
            noop(noop(noop({1: ic(
                noop())})))
        assert parse_output_into_pairs(out, err, 1)[0][0] == ('noop()', 'None')

    def test_expression_arguments(self):
        class klass():
            attr = 'yep'
        d = {'d': {1: 'one'}, 'k': klass}

        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(d['d'][1])
        pair = parse_output_into_pairs(out, err, 1)[0][0]
        assert pair == ("d['d'][1]", "'one'")

        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(d['k'].attr)
        pair = parse_output_into_pairs(out, err, 1)[0][0]
        assert pair == ("d['k'].attr", "'yep'")

    def test_multiple_calls_on_same_line(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(a); ic(b, c)  # noqa
        pairs = parse_output_into_pairs(out, err, 2)
        assert pairs[0][0] == ('a', '1')
        assert pairs[1] == [('b', '2'), ('c', '3')]

    def test_call_surrounded_by_expressions(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            noop(); ic(a); noop()  # noqa
        assert parse_output_into_pairs(out, err, 1)[0][0] == ('a', '1')

    def test_comments(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            """Comment."""; ic(); # Comment.  # noqa
        assert line_is_context_and_time(err.getvalue())

    def test_method_arguments(self):
        class Foo:
            def foo(self):
                return 'foo'
        f = Foo()
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(f.foo())
        assert parse_output_into_pairs(out, err, 1)[0][0] == ('f.foo()', "'foo'")

    def test_complicated(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            noop(); ic(); noop(); ic(a,  # noqa
                                     b, noop.__class__.__name__,  # noqa
                                         noop ()); noop()  # noqa
        pairs = parse_output_into_pairs(out, err, 2)
        assert line_is_context_and_time(err.getvalue().splitlines()[0])
        assert pairs[1] == [
            ('a', '1'), ('b', '2'), ('noop.__class__.__name__', "'function'"),
            ('noop ()', 'None')]

    def test_return_value(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            assert ic() is None
            assert ic(1) == 1
            assert ic(1, 2, 3) == (1, 2, 3)

    def test_different_name(self):
        from icecream import ic as foo
        with disable_coloring(), capture_standard_streams() as (out, err):
            foo()
        assert line_is_context_and_time(err.getvalue())

        newname = foo
        with disable_coloring(), capture_standard_streams() as (out, err):
            newname(a)
        pair = parse_output_into_pairs(out, err, 1)[0][0]
        assert pair == ('a', '1')

    def test_prefix_configuration(self):
        prefix = 'lolsup '
        with configure_icecream_output(prefix, stderr_print):
            with disable_coloring(), capture_standard_streams() as (out, err):
                ic(a)
        pair = parse_output_into_pairs(out, err, 1, prefix=prefix)[0][0]
        assert pair == ('a', '1')

        def prefix_function():
            return 'lolsup '
        with configure_icecream_output(prefix=prefix_function):
            with disable_coloring(), capture_standard_streams() as (out, err):
                ic(b)
        pair = parse_output_into_pairs(out, err, 1, prefix=prefix_function())[0][0]
        assert pair == ('b', '2')

    def test_output_function(self):
        lst = []

        def append_to(s):
            lst.append(s)

        with configure_icecream_output(ic.prefix, append_to):
            with capture_standard_streams() as (out, err):
                ic(a)
        assert not out.getvalue() and not err.getvalue()

        with configure_icecream_output(outputFunction=append_to):
            with capture_standard_streams() as (out, err):
                ic(b)
        assert not out.getvalue() and not err.getvalue()

        pairs = parse_output_into_pairs(out, '\n'.join(lst), 2)
        assert pairs == [[('a', '1')], [('b', '2')]]

    def test_enable_disable(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            assert ic(a) == 1
            assert ic.enabled

            ic.disable()
            assert not ic.enabled
            assert ic(b) == 2

            ic.enable()
            assert ic.enabled
            assert ic(c) == 3

        pairs = parse_output_into_pairs(out, err, 2)
        assert pairs == [[('a', '1')], [('c', '3')]]

    def test_arg_to_string_function(self):
        def hello(obj):
            return 'zwei'

        with configure_icecream_output(argToStringFunction=hello):
            with disable_coloring(), capture_standard_streams() as (out, err):
                eins = 'ein'
                ic(eins)
        pair = parse_output_into_pairs(out, err, 1)[0][0]
        assert pair == ('eins', 'zwei')

    def test_singledispatch_argument_to_string(self):
        def argument_to_string_tuple(obj):
            return "Dispatching tuple!"

        # Prepare input and output
        x = (1, 2)
        default_output = ic.format(x)

        # Register
        argumentToString.register(tuple, argument_to_string_tuple)
        assert tuple in argumentToString.registry
        assert str.endswith(ic.format(x), argument_to_string_tuple(x))

        # Unregister
        argumentToString.unregister(tuple)
        assert tuple not in argumentToString.registry
        assert ic.format(x) == default_output

    def test_single_argument_long_line_not_wrapped(self):
        # A single long line with one argument is not line wrapped.
        longStr = '*' * (ic.lineWrapWidth + 1)
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(longStr)
        pair = parse_output_into_pairs(out, err, 1)[0][0]
        assert len(err.getvalue()) > ic.lineWrapWidth
        assert pair == ('longStr', ic.argToStringFunction(longStr))

    def test_multiple_arguments_long_line_wrapped(self):
        # A single long line with multiple variables is line wrapped.
        val = '*' * int(ic.lineWrapWidth / 4)
        valStr = ic.argToStringFunction(val)

        v1 = v2 = v3 = v4 = val
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(v1, v2, v3, v4)

        pairs = parse_output_into_pairs(out, err, 4)
        assert pairs == [[(k, valStr)] for k in ['v1', 'v2', 'v3', 'v4']]

        lines = err.getvalue().splitlines()
        assert (
            lines[0].startswith(ic.prefix) and
            lines[1].startswith(' ' * len(ic.prefix)) and
            lines[2].startswith(' ' * len(ic.prefix)) and
            lines[3].startswith(' ' * len(ic.prefix)))

    def test_multiline_value_wrapped(self):
        # Multiline values are line wrapped.
        multilineStr = 'line1\nline2'
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(multilineStr)
        pair = parse_output_into_pairs(out, err, 2)[0][0]
        assert pair == ('multilineStr', ic.argToStringFunction(multilineStr))

    def test_include_context_single_line(self):
        i = 3
        with configure_icecream_output(includeContext=True):
            with disable_coloring(), capture_standard_streams() as (out, err):
                ic(i)

        pair = parse_output_into_pairs(out, err, 1)[0][0]
        assert pair == ('i', '3')

    def test_context_abs_path_single_line(self):
        i = 3
        with configure_icecream_output(includeContext=True, contextAbsPath=True):
            with disable_coloring(), capture_standard_streams() as (out, err):
                ic(i)
        # Output with absolute path can easily exceed line width, so no assert line num here.
        pairs = parse_output_into_pairs(out, err, 0)
        assert [('i', '3')] in pairs

    def test_values(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            # Test both 'asdf' and "asdf"; see
            # https://github.com/gruns/icecream/issues/53.
            ic(3, 'asdf', "asdf")

        pairs = parse_output_into_pairs(out, err, 1)
        assert pairs == [[(None, '3'), (None, "'asdf'"), (None, "'asdf'")]]

    def test_include_context_multi_line(self):
        multilineStr = 'line1\nline2'
        with configure_icecream_output(includeContext=True):
            with disable_coloring(), capture_standard_streams() as (out, err):
                ic(multilineStr)

        firstLine = err.getvalue().splitlines()[0]
        assert line_is_context(firstLine)

        pair = parse_output_into_pairs(out, err, 3)[1][0]
        assert pair == ('multilineStr', ic.argToStringFunction(multilineStr))

    def test_context_abs_path_multi_line(self):
        multilineStr = 'line1\nline2'
        with configure_icecream_output(includeContext=True, contextAbsPath=True):
            with disable_coloring(), capture_standard_streams() as (out, err):
                ic(multilineStr)

        firstLine = err.getvalue().splitlines()[0]
        assert line_is_abs_path_context(firstLine)

        pair = parse_output_into_pairs(out, err, 3)[1][0]
        assert pair == ('multilineStr', ic.argToStringFunction(multilineStr))

    def test_empty_repr_multiline_output_no_crash(self):
        # Regression test for https://github.com/gruns/icecream/pull/240:
        # formatPair() indexed value[0] unconditionally, which raised
        # IndexError on multiline output when repr() returned an empty string.
        class EmptyRepr:
            def __repr__(self):
                return ''

        class SingleCharRepr:
            def __repr__(self):
                return 'x'

        with configure_icecream_output(prefix='p' * 100):  # Force multiline output.
            with disable_coloring(), capture_standard_streams() as (out, err):
                ic(EmptyRepr())
                ic(SingleCharRepr())

        output = err.getvalue()
        assert 'EmptyRepr' in output
        assert 'SingleCharRepr' in output

    def test_empty_prefix_and_empty_repr_no_source_no_crash(self):
        class EmptyRepr:
            def __repr__(self):
                return ''

        debugger = icecream.IceCreamDebugger(prefix='')
        with capture_standard_streams() as (out, err):
            debugger.configureOutput(outputFunction=icecream.stderr_print)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', RuntimeWarning)
                eval('debugger(EmptyRepr())', {'debugger': debugger, 'EmptyRepr': EmptyRepr})

        self.assertEqual(err.getvalue(), '\n')

    def test_format(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            """comment"""; noop(); ic(  # noqa
                'sup'); noop()  # noqa
        """comment"""; noop(); s = ic.format(  # noqa
            'sup'); noop()  # noqa
        assert s == err.getvalue().rstrip()

    def test_multiline_invocation_with_comments(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(  # Comment.

                a,  # Comment.

                # Comment.

                b,  # Comment.

                )  # Comment.

        pairs = parse_output_into_pairs(out, err, 1)[0]
        assert pairs == [('a', '1'), ('b', '2')]

    def test_no_source_available_prints_values(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            with warnings.catch_warnings():
                # we ignore the warning so that it doesn't interfere
                # with parsing ic's output
                warnings.simplefilter("ignore")
                eval('ic(a, b)')
                pairs = parse_output_into_pairs(out, err, 1)
                self.assertEqual(pairs, [[(None, '1'), (None, "2")]])

    def test_no_source_available_prints_multiline(self):
        """
        This tests for a bug which caused only multiline prints to fail.
        """
        multilineStr = 'line1\nline2'
        with disable_coloring(), capture_standard_streams() as (out, err):
            with warnings.catch_warnings():
                # we ignore the warning so that it doesn't interfere
                # with parsing ic's output
                warnings.simplefilter("ignore")
                eval('ic(multilineStr)')
                pair = parse_output_into_pairs(out, err, 2)[0][0]
                self.assertEqual(pair, (None, ic.argToStringFunction(multilineStr)))

    def test_no_source_available_issues_exactly_one_warning(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            with warnings.catch_warnings(record=True) as all_warnings:
                eval('ic(a)')
                eval('ic(b)')
                assert len(all_warnings) == 1
                warning = all_warnings[-1]
                assert NO_SOURCE_AVAILABLE_WARNING_MESSAGE in str(warning.message)

    def test_single_tuple_argument(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic((a, b))

        pair = parse_output_into_pairs(out, err, 1)[0][0]
        self.assertEqual(pair, ('(a, b)', '(1, 2)'))

    def test_flat_medium_list_prints_on_one_line(self):
        """Flat medium-sized lists should not be split one item per line."""
        data = [1, 1, 1, 1, 1, 1, 1, 1,
                0, 0, 0, 0, 0, 0, 0, 0,
                0, 0, 0, 0,
                1, 1, 1, 1, 1,
                0, 1, 0, 1, 0, 1, 0]

        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(data)

        # The whole ic() call should fit on a single line.
        self.assertEqual(len(err.getvalue().strip().splitlines()), 1)

    def test_multiline_container_args(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic((a,
                b))
            ic([a,
                b])
            ic((a,
                b),
               [list(range(15)),
                list(range(15))])

        self.assertEqual(err.getvalue().strip(), """
ic| (a,
     b): (1, 2)
ic| [a,
     b]: [1, 2]
ic| (a,
     b): (1, 2)
    [list(range(15)),
     list(range(15))]: [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14],
                        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]]
        """.strip())

        with disable_coloring(), capture_standard_streams() as (out, err):
            with configure_icecream_output(includeContext=True):
                ic((a,
                    b),
                   [list(range(15)),
                    list(range(15))])

        lines = err.getvalue().strip().splitlines()
        self.assertRegex(
            lines[0],
            r'ic\| test_icecream.py:\d+ in test_multiline_container_args\(\)',
        )
        self.assertEqual('\n'.join(lines[1:]), """\
    (a,
     b): (1, 2)
    [list(range(15)),
     list(range(15))]: [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14],
                        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]]""")

    def test_multiple_tuple_arguments(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            ic((a, b), (b, a), a, b)

        pair = parse_output_into_pairs(out, err, 1)[0]
        self.assertEqual(pair, [
            ('(a, b)', '(1, 2)'), ('(b, a)', '(2, 1)'), ('a', '1'), ('b', '2')])

    def test_coloring(self):
        with capture_standard_streams() as (out, err):
            ic({1: 'str'})  # Output should be colored with ANSI control codes.

        assert has_ansi_escape_codes(err.getvalue())

    def test_configure_output_with_no_parameters(self):
        with self.assertRaises(TypeError):
            ic.configureOutput()

    def test_multiline_strings_output(self):

        test1 = "A\\veryvery\\long\\path\\to\\no\\even\\longer\\HelloWorld _01_Heritisfinallythe file.file"
        test2 = r"A\veryvery\long\path\to\no\even\longer\HelloWorld _01_Heritisfinallythe file.file"
        test3 = "line\nline"

        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test1)
            curr_res = err.getvalue().strip()
            expected = r"ic| test1: 'A\\veryvery\\long\\path\\to\\no\\even\\longer\\HelloWorld _01_Heritisfinallythe file.file'"
            self.assertEqual(curr_res, expected)
            del curr_res, expected

        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test2)
            curr_res = err.getvalue().strip()
            # expected = r"ic| test2: 'A\\veryvery\\long\\path\\to\\no\\even\\longer\\HelloWorld _01_Heritisfinallythe file.file'"
            expected = r"ic| test2: 'A\\veryvery\\long\\path\\to\\no\\even\\longer\\HelloWorld _01_Heritisfinallythe file.file'"
            self.assertEqual(curr_res, expected)
            del curr_res, expected

        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test3)
            curr_res = err.getvalue().strip()
            expected = r"""ic| test3: '''line
            line'''"""
            self.assertEqual(curr_res, expected)
            del curr_res, expected

    def test_sympy_dict_keys_do_not_crash(self):
        """Regression: ic() must not raise when dict keys are SymPy symbols."""

        try:
            import sympy as sp
        except Exception:
            self.skipTest("sympy not installed")

        x, y = sp.symbols("x y")
        d = {x: "hello", y: "world"}

        with disable_coloring(), capture_standard_streams() as (out, err):
            # If the bug regresses, this line raises TypeError.
            ic(d)

        s = err.getvalue().strip()
        # Basic sanity checks without assuming exact formatting or ordering.
        self.assertIn("ic|", s)
        self.assertIn("hello", s)
        self.assertIn("world", s)

    def test_non_ascii_characters_no_syntax_highlighting(self):
        """Test that non-ASCII characters skip syntax highlighting to avoid encoding issues."""
        # Test the helper function
        self.assertTrue(has_non_ascii_chars('Hello 世界'))
        self.assertTrue(has_non_ascii_chars('Привет мир'))
        self.assertFalse(has_non_ascii_chars('Hello World'))
        self.assertFalse(has_non_ascii_chars('123 ABC'))
        
        # Test that non-ASCII strings don't get ANSI escape codes (no syntax highlighting)
        with capture_standard_streams() as (out, err):
            ic('Hello 世界')
        
        output = err.getvalue()
        self.assertIn('Hello 世界', output)
        self.assertFalse(has_ansi_escape_codes(output))  # No syntax highlighting
        
        # Test that ASCII strings still get syntax highlighting
        with capture_standard_streams() as (out, err):
            ic('Hello World')
        
        output = err.getvalue()
        self.assertIn('Hello World', output)
        self.assertTrue(has_ansi_escape_codes(output))  # Has syntax highlighting

    def test_sympy_solve_result_does_not_crash(self):
        """Regression: ic() must handle SymPy solve() outputs."""

        try:
            import sympy as sp
        except Exception:
            self.skipTest("sympy not installed")

        x, y = sp.symbols("x y")
        res = sp.solve([x + 2, y - 2])   # list/dict of symbolic items

        with disable_coloring(), capture_standard_streams() as (out, err):
            ic(res)

        s = err.getvalue()
        self.assertIn("ic|", s)
        # Don’t assert exact text; just ensure something printed.
        self.assertTrue(len(s) > 0)
    
    def test_control_characters_escaped(self):
        """Test that control characters are properly escaped in output."""
        
        test_null = "hello\x00world"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_null)
        output = err.getvalue().strip()
        self.assertIn(r'\x00', output)
        self.assertIn(r"test_null: 'hello\x00world'", output)
        
        test_tab = "hello\tworld"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_tab)
        output = err.getvalue().strip()
        self.assertIn(r'\t', output)
        self.assertIn(r"test_tab: 'hello\tworld'", output)
        
        test_bs = "hello\bworld"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_bs)
        output = err.getvalue().strip()
        self.assertIn(r'\b', output)
        self.assertIn(r"test_bs: 'hello\bworld'", output)

    def test_invisible_unicode_escaped(self):
        """Test that invisible Unicode characters are properly escaped."""
        
        test_zwsp = "hello\u200bworld"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_zwsp)
        output = err.getvalue().strip()
        self.assertIn(r'\u200b', output)
        self.assertIn(r"test_zwsp: 'hello\u200bworld'", output)
        
        test_nbsp = "hello\u00a0world"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_nbsp)
        output = err.getvalue().strip()
        self.assertIn(r'\u00a0', output)
        self.assertIn(r"test_nbsp: 'hello\u00a0world'", output)

    def test_newline_only_strings(self):
        """Test strings with only newlines (baseline compatibility)."""
        
        test_baseline1 = "line\nline"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_baseline1)
        output = err.getvalue().strip()
        self.assertIn("'''line\n                     line'''", output)
        
        test_baseline2 = "line1\nline2"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_baseline2)
        output = err.getvalue().strip()
        self.assertIn("'''line1\n                     line2'''", output)
        
        test_other_newline = "first\nsecond\nthird"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_other_newline)
        output = err.getvalue().strip()
        self.assertIn("'''first\n                         second\n                         third'''", output)

    def test_backslash_escaping(self):
        """Test that backslashes are properly escaped."""
        
        test_backslash = "path\\to\\file"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_backslash)
        output = err.getvalue().strip()
        self.assertIn(r'path\\to\\file', output)
        
        test_bs_ctrl = "path\\to\tfile"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_bs_ctrl)
        output = err.getvalue().strip()
        self.assertIn(r'path\\to\tfile', output)

    def test_normal_strings_unchanged(self):
        """Test that normal strings without control chars work as expected."""
        
        test_normal = "hello world"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_normal)
        output = err.getvalue().strip()
        self.assertIn("test_normal: 'hello world'", output)
        
        test_unicode = "hello 世界 🌍"
        with disable_coloring(), capture_standard_streams() as (_, err):
            ic(test_unicode)
        output = err.getvalue().strip()
        self.assertIn("test_unicode: 'hello 世界 🌍'", output)

    def test_no_color_disables_coloring(self):
        originalNoColor = ic.noColor
        originalOutputFunction = ic.outputFunction
        try:
            ic.configureOutput(noColor=True)
            with capture_standard_streams() as (out, err):
                ic({1: 'str'})
            self.assertFalse(has_ansi_escape_codes(err.getvalue()))
            self.assertIn('ic|', err.getvalue())
        finally:
            ic.configureOutput(noColor=originalNoColor)
            ic.outputFunction = originalOutputFunction

    def test_no_color_with_use_stdout(self):
        originalNoColor = ic.noColor
        originalOutputFunction = ic.outputFunction
        try:
            ic.configureOutput(noColor=True)
            ic.use_stdout()
            with capture_standard_streams() as (out, err):
                ic({1: 'str'})
            self.assertFalse(has_ansi_escape_codes(out.getvalue()))
            self.assertIn('ic|', out.getvalue())
            self.assertEqual(err.getvalue(), '')
        finally:
            ic.configureOutput(noColor=originalNoColor)
            ic.outputFunction = originalOutputFunction

    def test_no_color_with_use_stderr(self):
        originalNoColor = ic.noColor
        originalOutputFunction = ic.outputFunction
        try:
            ic.configureOutput(noColor=True)
            ic.use_stderr()
            with capture_standard_streams() as (out, err):
                ic({1: 'str'})
            self.assertFalse(has_ansi_escape_codes(err.getvalue()))
            self.assertIn('ic|', err.getvalue())
        finally:
            ic.configureOutput(noColor=originalNoColor)
            ic.outputFunction = originalOutputFunction

    def test_no_color_toggle(self):
        originalNoColor = ic.noColor
        originalOutputFunction = ic.outputFunction
        try:
            # Disable colors
            ic.configureOutput(noColor=True)
            with capture_standard_streams() as (out, err):
                ic({1: 'str'})
            self.assertFalse(has_ansi_escape_codes(err.getvalue()))

            # Re-enable colors
            ic.configureOutput(noColor=False)
            with capture_standard_streams() as (out, err):
                ic({1: 'str'})
            self.assertTrue(has_ansi_escape_codes(err.getvalue()))
        finally:
            ic.configureOutput(noColor=originalNoColor)
            ic.outputFunction = originalOutputFunction

    def test_no_color_with_explicit_output_function(self):
        originalNoColor = ic.noColor
        originalOutputFunction = ic.outputFunction
        captured = []
        custom_func = lambda s: captured.append(s)
        try:
            ic.configureOutput(noColor=True, outputFunction=custom_func)
            ic(123)
            self.assertTrue(len(captured) > 0)
            self.assertIs(ic.outputFunction, custom_func)
        finally:
            ic.configureOutput(noColor=originalNoColor)
            ic.outputFunction = originalOutputFunction

    def test_with_timer_decorator(self):
        @ic.timer
        def timed_noop():
            pass

        with disable_coloring(), capture_standard_streams() as (out, err):
            timed_noop()

        output = err.getvalue().strip()
        func_name = timed_noop.__name__

        pattern = rf"^ic\| {func_name} took {TIMER_DURATION_RE_DECORATOR}$"
        self.assertRegex(output, pattern)

    def test_timer_decorator_nested(self):
        @ic.timer
        def outer_method():
            @ic.timer
            def inner_method():
                return

            inner_method()
            return

        with disable_coloring(), capture_standard_streams() as (out, err):
            outer_method()
        lines = err.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 2)

        # Inner finishes first (printed first)
        self.assertRegex(
            lines[0], rf"^ic\| inner_method took {TIMER_DURATION_RE_DECORATOR}$"
        )
        self.assertRegex(
            lines[1], rf"^ic\| outer_method took {TIMER_DURATION_RE_DECORATOR}$"
        )

    def test_timer_format_duration_rounds_up_into_next_unit(self):
        timer = ic.timer
        self.assertEqual(timer.format_duration(0.9999996), "1.00s")
        self.assertEqual(timer.format_duration(0.0009999996), "1.00ms")
        self.assertEqual(timer.format_duration(9.99999999e-7), "1.00us")
        self.assertEqual(timer.format_duration(59.999), "1m 0.00s")
        self.assertEqual(timer.format_duration(119.996), "2m 0.00s")
        self.assertEqual(timer.format_duration(3599.999), "1h 0m 0.00s")
        self.assertEqual(timer.format_duration(3661.5), "1h 1m 1.50s")
        self.assertEqual(timer.format_duration(3252.905), "54m 12.91s")
        self.assertEqual(timer.format_duration(0.5), "500.00ms")

    def test_timer_decorator_return_value(self):
        @ic.timer
        def add(x: int, y: int) -> int:
            return x + y

        with disable_coloring(), capture_standard_streams() as (out, err):
            result: int = add(a, b)
        self.assertEqual(result, a + b)
        self.assertEqual(out.getvalue(), "")
        pattern = rf"^ic\| add took {TIMER_DURATION_RE_DECORATOR}$"
        self.assertRegex(err.getvalue().strip(), pattern)

    def test_timer_decorator_with_arguments(self):
        @ic.timer
        def add(x, y=0):
            return x + y

        with disable_coloring(), capture_standard_streams() as (out, err):
            result = add(a, y=b)
        self.assertEqual(result, a + b)
        self.assertEqual(out.getvalue(), "")
        pattern = rf"^ic\| add took {TIMER_DURATION_RE_DECORATOR}$"
        self.assertRegex(err.getvalue().strip(), pattern)

    def test_timer_decorator_when_disabled(self):
        try:
            ic.disable()
            with capture_standard_streams() as (out, err):
                noop_with_time_decorator()
        finally:
            ic.enable()
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(out.getvalue(), "")

    def test_timer_decorator_output_on_exception(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            with self.assertRaises(ValueError):
                raise_value_error()
        pattern = (
            rf"^ic\| {raise_value_error.__name__} took {TIMER_DURATION_RE_DECORATOR}$"
        )
        self.assertRegex(err.getvalue().strip(), pattern)

    def test_timer_decorator_prefix_configuration(self):
        prefix = "timer> "
        with configure_icecream_output(prefix=prefix, outputFunction=stderr_print):
            with capture_standard_streams() as (out, err):
                noop_with_time_decorator()
        pattern = rf"^timer> {noop_with_time_decorator.__name__} took {TIMER_DURATION_RE_DECORATOR}$"
        self.assertRegex(err.getvalue().strip(), pattern)

    def test_timer_decorator_output_function(self):
        lst = []
        with configure_icecream_output(outputFunction=lambda s: lst.append(s)):
            noop_with_time_decorator()
        self.assertEqual(len(lst), 1)
        pattern = rf"^ic\| {noop_with_time_decorator.__name__} took {TIMER_DURATION_RE_DECORATOR}$"
        self.assertRegex(lst[0], pattern)

    def test_timer_decorator_preserves_function_metadata(self):
        def original():
            """My docstring."""
            pass

        wrapped = ic.timer(original)
        self.assertEqual(wrapped.__name__, original.__name__)
        self.assertEqual(wrapped.__doc__, original.__doc__)

    def test_timer_decorator_unnamed_callables(self):
        class Adder:
            def __call__(self, value, increment=1):
                return value + increment

        for enabled in (True, False):
            for func in (Adder(), functools.partial(Adder(), increment=3)):
                with self.subTest(enabled=enabled, callable=type(func).__name__):
                    output = []
                    debugger = icecream.IceCreamDebugger(outputFunction=output.append)
                    debugger.enabled = enabled
                    wrapped = debugger.timer(func)
                    self.assertEqual(wrapped(4, increment=2), 6)
                    self.assertIs(wrapped.__wrapped__, func)
                    if enabled:
                        self.assertRegex(
                            output[0],
                            rf"^ic\| {type(func).__name__} took {TIMER_DURATION_RE_DECORATOR}$"
                        )
                    else:
                        self.assertEqual(output, [])

    def test_timer_decorator_unnamed_callable_exception(self):
        error = ValueError('original failure')

        class Failing:
            def __call__(self):
                raise error

        for enabled in (True, False):
            for func in (Failing(), functools.partial(Failing())):
                with self.subTest(enabled=enabled, callable=type(func).__name__):
                    output = []
                    debugger = icecream.IceCreamDebugger(outputFunction=output.append)
                    debugger.enabled = enabled
                    with self.assertRaises(ValueError) as caught:
                        debugger.timer(func)()
                    self.assertIs(caught.exception, error)
                    if enabled:
                        self.assertRegex(
                            output[0],
                            rf"^ic\| {type(func).__name__} took {TIMER_DURATION_RE_DECORATOR}$"
                        )
                    else:
                        self.assertEqual(output, [])

    def test_timer_context_manager_basic(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            with ic.timer:
                noop()

        self.assertRegex(err.getvalue(), TIMER_DURATION_RE_CONTEXT_MANAGER)

    def test_timer_context_manager_measures_elapsed_time(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            with ic.timer:
                time.sleep(0.1)
                noop()
        match = re.search(TIMER_DURATION_RE_CONTEXT_MANAGER, err.getvalue())

        self.assertIsNotNone(match)

        value, unit = float(match.group(1)), match.group(2)

        multiplier = {"ns": 0.000001, "us": 0.001, "ms": 1, "s": 1000}
        duration_ms = value * multiplier[unit]

        self.assertGreater(duration_ms, 50)

    def test_timer_context_manager_propagates_exception(self):
        with disable_coloring(), capture_standard_streams() as (out, err):
            with self.assertRaises(ValueError):
                with ic.timer:
                    raise ValueError("Raised Error in timer block.")
        self.assertRegex(err.getvalue(), TIMER_DURATION_RE_CONTEXT_MANAGER)

    def test_timer_context_manager_exit_without_enter(self):
        with self.assertRaises(RuntimeError) as ctx:
            ic.timer.__exit__(None, None, None)
        self.assertIn("__enter__", str(ctx.exception))

    def test_timer_context_manager_when_disabled(self):
        try:
            ic.disable()
            with disable_coloring(), capture_standard_streams() as (out, err):
                with ic.timer:
                    noop()
        finally:
            ic.enable()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "")

    def test_timer_context_manager_resets_enter_time_after_exit(self):
        timer = ic.timer
        with disable_coloring(), capture_standard_streams() as (out, err):
            with timer:
                noop()

        self.assertIsNone(timer._enter_time)
        with self.assertRaises(RuntimeError) as ctx:
            timer.__exit__(None, None, None)
        self.assertIn("__enter__", str(ctx.exception))
