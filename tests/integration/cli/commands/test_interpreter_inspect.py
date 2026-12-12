# Copyright 2022 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

import json
import os
import shutil

from pex.interpreter import PythonInterpreter
from pex.pep_425 import CompatibilityTags
from pex.pep_508 import MarkerEnvironment
from pex.typing import TYPE_CHECKING, cast
from pex.venv.virtualenv import InstallationChoice, Virtualenv
from testing import IntegResults
from testing.cli import run_pex3
from testing.pytest_utils.tmp import Tempdir

if TYPE_CHECKING:
    from typing import Any, Dict, Optional


def inspect(
    *args,  # type: str
    **popen_kwargs  # type: str
):
    # type: (...) -> IntegResults
    return run_pex3("interpreter", "inspect", *args, **popen_kwargs)


def assert_inspect(
    *args,  # type: str
    **popen_kwargs  # type: str
):
    # type: (...) -> IntegResults

    result = inspect(*args, **popen_kwargs)
    result.assert_success()
    return result


def test_inspect_default():
    # type: () -> None
    result = assert_inspect()
    assert result.interpreter.binary == result.output.strip()


def assert_default_verbose_data(
    *args,  # type: str
    **popen_kwargs  # type: str
):
    # type: (...) -> Dict[str, Any]

    return assert_verbose_data(None, *args, **popen_kwargs)


def assert_verbose_data(
    interpreter,  # type: Optional[PythonInterpreter]
    *args,  # type: str
    **popen_kwargs  # type: str
):
    # type: (...) -> Dict[str, Any]

    result = assert_inspect(*args, **popen_kwargs)
    data = json.loads(result.output)
    assert (interpreter or result.interpreter).binary == data.pop("path")
    return cast("Dict[str, Any]", data)


def test_inspect_default_verbose():
    # type: () -> None

    data = assert_default_verbose_data("-v")
    assert data, "There should be additional verbose details beyond just 'path'."


def assert_marker_environment(data):
    # type: (Dict[str, Any]) -> None
    assert PythonInterpreter.get().identity.env_markers == MarkerEnvironment(
        **data.pop("marker_environment")
    )


def test_inspect_default_markers():
    # type: () -> None

    data = assert_default_verbose_data("-m")
    assert_marker_environment(data)
    assert not data


def assert_compatible_tags(data):
    assert PythonInterpreter.get().identity.supported_tags == CompatibilityTags.from_strings(
        data.pop("compatible_tags")
    )


def test_inspect_default_tags():
    # type: () -> None

    data = assert_default_verbose_data("-t")
    assert_compatible_tags(data)
    assert not data


def test_inspect_default_combined():
    # type: () -> None

    data = assert_default_verbose_data("-vmt")
    assert_marker_environment(data)
    assert_compatible_tags(data)
    assert data, (
        "There should be additional verbose details beyond just 'path', 'marker_environment' and "
        "'compatible_tags'."
    )


def test_inspect_all():
    # type: () -> None
    assert [pi.binary for pi in PythonInterpreter.all()] == assert_inspect(
        "--all"
    ).output.splitlines()


def test_inspect_interpreter_selection(
    py27,  # type: PythonInterpreter
    py39,  # type: PythonInterpreter
    py311,  # type: PythonInterpreter
):
    # type: (...) -> None

    assert [py27.binary, py311.binary] == assert_inspect(
        "--python", py27.binary, "--python", py311.binary
    ).output.splitlines()

    assert [py39.binary, py311.binary] == assert_inspect(
        "--all", "--python-path", os.pathsep.join([os.path.dirname(py39.binary), py311.binary])
    ).output.splitlines()

    assert [py39.binary] == assert_inspect(
        "--interpreter-constraint",
        "<3.11",
        "--python-path",
        os.pathsep.join([os.path.dirname(py39.binary), py311.binary]),
    ).output.splitlines()


def test_inspect_distributions(tmpdir):
    # type: (Tempdir) -> None

    venv = Virtualenv.create(venv_dir=tmpdir.join("venv"), install_pip=InstallationChoice.YES)
    venv.interpreter.execute(args=["-mpip", "install", "ansicolors==1.1.8", "cowsay==5.0"])

    data = assert_verbose_data(venv.interpreter, "-vd", "--python", venv.interpreter.binary)
    assert {"pip", "ansicolors", "cowsay"}.issubset(data["distributions"].keys())


def test_inspect_verbose_missing_base(
    tmpdir,  # type: Tempdir
    py311,  # type:PythonInterpreter
):
    # type: (...) -> None

    base_prefix = tmpdir.join("py311")
    shutil.copytree(py311.prefix, base_prefix)

    base_interpreter = PythonInterpreter.from_binary(
        os.path.join(base_prefix, os.path.relpath(py311.binary, py311.prefix))
    )
    venv = Virtualenv.create(tmpdir.join("venv"), interpreter=base_interpreter, copies=True)

    result = run_pex3("interpreter", "inspect", "-v", "--python", venv.interpreter.binary)
    result.assert_success()
    results_with_base = json.loads(result.output)

    shutil.rmtree(base_prefix)
    result = run_pex3("interpreter", "inspect", "-v", "--python", venv.interpreter.binary)
    result.assert_success()

    results_without_base = json.loads(result.output)
    assert results_with_base != results_without_base

    del results_with_base["base_interpreter"]
    assert results_with_base == results_without_base
    assert (
        "Failed to determine base interpreter for venv interpreter {interpreter}".format(
            interpreter=venv.interpreter.binary
        )
        in result.error
    )
