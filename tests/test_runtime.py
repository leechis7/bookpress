import os
import sys
import unittest
from unittest.mock import patch

from bookpress.runtime import worker_command


class WorkerCommandTests(unittest.TestCase):
    def test_source_uses_module(self):
        with patch.object(sys, "frozen", False, create=True), patch.dict(
            os.environ, {"BOOKPRESS_PYTHON": "/python with spaces/python"}
        ):
            self.assertEqual(worker_command(), ("/python with spaces/python", ["-m", "bookpress"]))

    def test_executable_runs_itself_without_python_flags(self):
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", "C:/프로그램 폴더/Bookpress.exe"
        ), patch.dict(os.environ, {"BOOKPRESS_PYTHON": "unrelated-python"}):
            self.assertEqual(worker_command(), ("C:/프로그램 폴더/Bookpress.exe", []))

    def test_pythonw_worker_keeps_standard_output(self):
        with patch.object(sys, "frozen", False, create=True), patch.dict(
            os.environ, {"BOOKPRESS_PYTHON": "pythonw.exe"}
        ):
            self.assertEqual(worker_command(), ("python.exe", ["-m", "bookpress"]))
