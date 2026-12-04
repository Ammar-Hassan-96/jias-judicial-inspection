"""Runs the WHOLE test suite with all outside network access blocked, then reports any attempt.
Usage: python run_offline_proof.py     (exit code 0 = no outside connection was attempted and all tests passed)"""
import sys
import unittest

import offline_guard

offline_guard.install()
suite = unittest.defaultTestLoader.discover(".", pattern="test_*.py")
result = unittest.TextTestRunner(verbosity=1).run(suite)
print(f"\nOUTSIDE NETWORK ATTEMPTS: {len(offline_guard.ATTEMPTS)}", offline_guard.ATTEMPTS[:10])
sys.exit(0 if result.wasSuccessful() and not offline_guard.ATTEMPTS else 1)
