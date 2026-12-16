# Copyright 2026 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import

import pytest

from pex.interpreter_implementation import InterpreterImplementation
from pex.pep_503 import ProjectName
from pex.resolve.locked_resolve import FileArtifact
from pex.resolve.lockfile import json_codec
from pex.typing import TYPE_CHECKING
from testing import UvPython, ensure_uv_python, run_pex_command
from testing.cli import run_pex3
from testing.pytest_utils.tmp import Tempdir

if TYPE_CHECKING:
    from typing import Set


@pytest.mark.parametrize(
    "implementation",
    [
        pytest.param(InterpreterImplementation.CPYTHON_FREE_THREADED, id="free-threaded"),
        pytest.param(InterpreterImplementation.CPYTHON_GIL, id="gil"),
    ],
)
def test_universal_lock_cpython_abi_variant(
    tmpdir,  # type: Tempdir
    implementation,  # type: InterpreterImplementation.Value
):
    # type: (...) -> None

    python = ensure_uv_python(UvPython(3, 14, implementation=implementation))
    lock_file = tmpdir.join("lock.json")

    # N.B.: MarkupSafe 3.0.3 ships no pure-Python wheels; so `--no-build` requires `cp` wheels.
    run_pex3(
        "lock",
        "create",
        "--python-path",
        python,
        "--style",
        "universal",
        "--interpreter-constraint",
        "{implementation}==3.14.*".format(implementation=implementation.alias),
        "--no-build",
        "markupsafe==3.0.3",
        "-o",
        lock_file,
    ).assert_success()

    lock = json_codec.load(lock_file)
    assert 1 == len(lock.locked_resolves)
    locked_requirements = lock.locked_resolves[0].locked_requirements
    assert 1 == len(locked_requirements)
    markupsafe = locked_requirements[0]
    assert ProjectName("markupsafe") == markupsafe.pin.project_name

    abis = set()  # type: Set[str]
    for artifact in markupsafe.iter_artifacts():
        assert isinstance(artifact, FileArtifact)
        abis.update(tag.abi for tag in artifact.parse_tags())
    assert ("cp314t" if implementation.free_threaded else "cp314") in abis

    run_pex_command(
        args=["--lock", lock_file, "--", "-c", "import markupsafe._speedups"], python=python
    ).assert_success()
