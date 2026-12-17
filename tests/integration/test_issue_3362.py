# Copyright 2026 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import


import pytest

from pex.compatibility import commonpath
from pex.typing import TYPE_CHECKING
from testing import PY_VER, run_pex_command
from testing.cli import run_pex3
from testing.pytest_utils.tmp import Tempdir

if TYPE_CHECKING:
    from typing import List


@pytest.mark.skipif(PY_VER < (3, 6), reason="sdev_logging_utils requires f-string support")
@pytest.mark.parametrize(
    "avoid_downloads_args",
    [
        pytest.param(["--avoid-downloads"], id="pip-report"),
        pytest.param(["--no-avoid-downloads"], id="pip-download"),
    ],
)
def test_vcs_subdir_lock(
    tmpdir,  # type: Tempdir
    avoid_downloads_args,  # type: List[str]
):
    # type: (...) -> None

    pex_root = tmpdir.join("pex-root")
    lock = tmpdir.join("lock.json")
    run_pex3(
        "lock",
        "create",
        "--pex-root",
        pex_root,
        "--indent",
        "2",
        "-o",
        lock,
        (
            "sdev_logging_utils @ "
            "git+https://github.com/SerialDev/sdev_py_utils.git@bd4d36a0"
            "#subdirectory=sdev_logging_utils"
        ),
        *avoid_downloads_args
    ).assert_success()
    result = run_pex_command(
        args=[
            "--pex-root",
            pex_root,
            "--runtime-pex-root",
            pex_root,
            "--lock",
            lock,
            "--",
            "-c",
            "import sdev_logging_utils; print(sdev_logging_utils.__file__)",
        ]
    )
    result.assert_success()
    assert pex_root == commonpath((pex_root, result.output.strip()))
