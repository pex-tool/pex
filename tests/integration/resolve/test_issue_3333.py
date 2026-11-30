# Copyright 2026 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import, print_function

from pex.typing import TYPE_CHECKING
from testing import PY311, ensure_python_interpreter
from testing.cli import run_pex3
from testing.pytest_utils.tmp import Tempdir

if TYPE_CHECKING:
    from typing import List


ORIGINAL_REQUIREMENTS = [
    'six==1.16.0; sys_platform == "linux"',
    'six==1.17.0; sys_platform == "darwin"',
    "psycopg-binary==3.2.4",
]
UPDATED_REQUIREMENTS = [
    'six==1.16.0; sys_platform == "linux"',
    'six==1.17.0; sys_platform == "darwin"',
    "psycopg-binary==3.2.5",
]


def assert_sync(
    tmpdir,  # type: Tempdir
    original_requirements_args,  # type: List[str]
    updated_requirements_args,  # type: List[str]
):
    # type: (...) -> None

    py311 = ensure_python_interpreter(PY311)
    lock_file = tmpdir.join("lock.json")

    common_args = [
        "--style",
        "universal",
        "--interpreter-constraint",
        "==3.11.*",
        "--target-system",
        "linux",
        "--target-system",
        "mac",
        "--indent",
        "2",
    ]

    create_args = ["lock", "create", "-o", lock_file] + common_args + original_requirements_args
    run_pex3(*create_args, python=py311).assert_success()

    sync_args = ["lock", "sync", "--lock", lock_file] + common_args + updated_requirements_args
    run_pex3(*sync_args, python=py311).assert_success()


def test_sync_via_positional_requirements(tmpdir):
    # type: (Tempdir) -> None

    assert_sync(tmpdir, ORIGINAL_REQUIREMENTS, UPDATED_REQUIREMENTS)


def test_sync_via_requirements_files(tmpdir):
    # type: (Tempdir) -> None

    with open(tmpdir.join("before.txt"), "w") as before_fp:
        for req in ORIGINAL_REQUIREMENTS:
            print(req, file=before_fp)

    with open(tmpdir.join("after.txt"), "w") as after_fp:
        for req in UPDATED_REQUIREMENTS:
            print(req, file=after_fp)

    assert_sync(tmpdir, ["-r", before_fp.name], ["-r", after_fp.name])
