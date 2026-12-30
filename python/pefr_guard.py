#!/usr/bin/env python3
"""
pefr_guard.py -- the one wrapper every PEFR command's main() runs inside.

An input a command cannot read (bytes that are not UTF-8, a malformed CSV row, a folder it may not read) ends with one line on stderr and exit 2, never a traceback: the same exit code the
commands already give for a folder that does not exist. Only those error types (a decode error, a CSV error, an operating-system error such as a missing or unreadable file) are caught; any other exception is a bug and still shows its traceback.
"""
import csv
import functools
import sys


def guarded(function):
    @functools.wraps(function)
    def run(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (UnicodeDecodeError, csv.Error, OSError) as error:
            print(f"error: an input could not be read: {type(error).__name__}: {error}", file=sys.stderr)
            return 2
    return run


def safe_name(name):
    """True when a sample or tool name is a plain folder or file name: not empty, not '.' or '..', and with no path separator, drive colon or control character. The names come from tables, and a
    name such as '../x' would otherwise be joined onto a folder the command writes into."""
    return bool(name) and name not in (".", "..") and not any(c in name for c in '/\\:') and not any(ord(c) < 32 for c in name)


def positive_int(value, default):
    """value as a whole number above 0, else default. For a command-line cap or an environment variable that a user may have set to text, zero or a negative number: the default stands, no crash."""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default
