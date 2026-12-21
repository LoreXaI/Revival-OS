# SPDX-License-Identifier: GPL-3.0-or-later
"""Include the closure namespace in QK-01's ordinary unittest discovery."""
import unittest

from mem03.closure import test_consolidate, test_observer, test_transfer


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(loader.loadTestsFromModule(module)
                              for module in (test_consolidate, test_observer, test_transfer))
