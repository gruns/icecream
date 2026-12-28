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

# Keep these available even if a debugger is installed under one of their names.
from builtins import delattr, getattr, setattr
from typing import Dict, Optional, Tuple
import icecream

builtins = __import__('builtins')
_missing = object()
_installed: Dict[str, Tuple[icecream.IceCreamDebugger, object]] = {}


def install(
    ic: str = 'ic',
    configured_ic: Optional[icecream.IceCreamDebugger] = None
) -> None:
    if configured_ic is None:
        configured_ic = icecream.ic

    # Only a name in the module dictionary is a built-in binding.
    previous = builtins.__dict__.get(ic, _missing)
    # Reconfiguring our own alias should still take one uninstall to undo.
    if ic in _installed:
        debugger, original = _installed[ic]
        if previous is debugger:
            previous = original
    setattr(builtins, ic, configured_ic)
    _installed[ic] = (configured_ic, previous)


def uninstall(ic: str = 'ic') -> None:
    installed = _installed.pop(ic, None)
    current = getattr(builtins, ic)
    if installed is None:
        return
    debugger, previous = installed
    if current is not debugger:
        return
    if previous is _missing:
        delattr(builtins, ic)
    else:
        setattr(builtins, ic, previous)
