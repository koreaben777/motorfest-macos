#!/usr/bin/env python3
"""Copy the hard error code out of a Wine source tree, unchanged, for the harnesses.

ntdll:  everything between the end of NtDisplayString and the end of NtRaiseHardError
        (the patch puts its helpers there; the unpatched tree has only the stub).
user32: the User32ServiceNotification function, if the tree has it.
"""
import sys
from pathlib import Path


def function_end(text, start):
    """Index just past the closing brace of the function that starts at `start`."""
    end = text.find('\n}\n', start)
    if end < 0:
        sys.exit('function end not found')
    return end + 3


def main():
    tree, what, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    if what == 'ntdll':
        text = (tree / 'dlls/ntdll/unix/system.c').read_text()
        start = function_end(text, text.index('NTSTATUS WINAPI NtDisplayString('))
        end = function_end(text, text.index('NTSTATUS WINAPI NtRaiseHardError('))
        code = text[start:end]
    elif what == 'user32':
        text = (tree / 'dlls/user32/user_main.c').read_text()
        start = text.find('static NTSTATUS WINAPI User32ServiceNotification(')
        code = text[start:function_end(text, start)] if start >= 0 else ''
    else:
        sys.exit('usage: extract.py TREE ntdll|user32 OUT')
    out.write_text(code)


main()
