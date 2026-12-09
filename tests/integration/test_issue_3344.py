# Copyright 2026 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import

import os
import subprocess

import pytest

from pex.cache import root
from pex.common import environment_as
from pex.compatibility import commonpath
from pex.typing import TYPE_CHECKING
from testing import make_env, run_pex_command
from testing.pytest_utils.tmp import Tempdir

if TYPE_CHECKING:
    from typing import Callable, List


def create_pex_with_pex_root_flag(
    pex_root,  # type: str
    home_dir,  # type: str
    args,  # type: List[str]
):
    run_pex_command(
        args=["--pex-root", pex_root] + args,
        env=make_env(HOME=home_dir, PEX_ROOT=None, XDG_CACHE_HOME=None),
    ).assert_success()


def create_pex_with_pex_root_env_var(
    pex_root,  # type: str
    home_dir,  # type: str
    args,  # type: List[str]
):
    run_pex_command(
        args=args, env=make_env(HOME=home_dir, PEX_ROOT=pex_root, XDG_CACHE_HOME=None)
    ).assert_success()


@pytest.mark.parametrize(
    "create_pex",
    [
        pytest.param(create_pex_with_pex_root_flag, id="--pex-root"),
        pytest.param(create_pex_with_pex_root_env_var, id="PEX_ROOT"),
    ],
)
def test_pex_root_leak(
    create_pex,  # type: Callable[[str, str, List[str]], None]
    tmpdir,  # type: Tempdir
):
    # type: (...) -> None

    home_dir = tmpdir.join("home")
    pex_root = tmpdir.join("pex-root")

    with environment_as(HOME=home_dir, XDG_CACHE_HOME=None):
        default_pex_root = root.path(cache=False)
        assert home_dir == commonpath(
            (home_dir, default_pex_root)
        ), "home_dir: {home_dir}\ndefault_pex_root: {default_pex_root}".format(
            home_dir=home_dir, default_pex_root=default_pex_root
        )

    deps_pex = tmpdir.join("deps.pex")
    create_pex(pex_root, home_dir, ["cowsay<6", "-o", deps_pex])
    assert not os.path.exists(default_pex_root)

    cowsay_pex = tmpdir.join("deps.pex")
    create_pex(
        pex_root, home_dir, ["--requirements-pex", deps_pex, "-c", "cowsay", "-o", cowsay_pex]
    )
    assert not os.path.exists(default_pex_root)

    assert b"| Moo! |" in subprocess.check_output(args=[cowsay_pex, "Moo!"])
