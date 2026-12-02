#!/usr/bin/env python3
"""Strict JSON reading for benchmark contracts: no duplicate keys, no NaN or Infinity, no number that overflows to infinity.

Standard library only. Used by benchmark_panels.py and benchmark_submission.py.
"""
import json
import math


def _unique(pairs):
    keys = [key for key, _value in pairs]
    repeated = sorted({key for key in keys if keys.count(key) > 1})
    if repeated:
        raise ValueError("duplicate JSON key(s): " + ", ".join(repeated))
    return dict(pairs)


def _finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"non-finite number is not allowed: {text}")
    return value


def _constant(text):
    raise ValueError(f"non-finite number is not allowed: {text}")


def loads(text):
    return json.loads(text, object_pairs_hook=_unique, parse_float=_finite, parse_constant=_constant)
