"""Shared test gate for tests that need the real toolchain.

Without the toolchain such tests are skipped, unless AMASCA_REQUIRE_TOOLCHAIN=1,
in which case every test in the class fails with the reason instead.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from verification import toolchain  # noqa: E402

REASON = toolchain.unavailable_reason()
_UNSET = object()


def gate(cls, reason=_UNSET, required=None):
    """Class decorator: run, skip, or fail every test depending on toolchain state.

    reason/required default to the real toolchain state and environment; tests
    pass them explicitly (reason=None means "toolchain present").
    """
    reason = REASON if reason is _UNSET else reason
    required = toolchain.required() if required is None else required
    if not reason:
        return cls
    if not required:
        return unittest.skip(reason)(cls)

    @classmethod
    def setUpClass(klass):  # noqa: N802
        raise AssertionError(f"{toolchain.REQUIRE_ENV}=1 but {reason}")

    cls.setUpClass = setUpClass
    return cls
