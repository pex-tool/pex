# Copyright 2026 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import

import os
import subprocess
from hashlib import sha256
from textwrap import dedent

import pytest

from pex.cache_helper import CacheHelper
from pex.common import safe_copy, safe_open
from pex.rc.pexrc import MIN_PEXRC_VERSION, ensure_pexrc, pexrc_info
from pex.sysconfig import SysPlatform
from testing import run_pex_command
from testing.pytest_utils.tmp import Tempdir


@pytest.fixture
def pexrc_base_url(tmpdir):
    # type: (Tempdir) -> str
    pexrc = ensure_pexrc()
    pexrc_file_name = "pexrc-{suffix}".format(
        suffix=pexrc_info(SysPlatform.CURRENT).platform_suffix()
    )
    pexrc_hash = CacheHelper.hash(pexrc, hasher=sha256)

    mirror_dir = tmpdir.join("mirror")
    version_dir = os.path.join(mirror_dir, "v{version}".format(version=MIN_PEXRC_VERSION.raw))
    os.makedirs(version_dir)

    safe_copy(pexrc, os.path.join(version_dir, pexrc_file_name))
    with safe_open(
        os.path.join(
            version_dir,
            "{pexrc_file_name}.sha256".format(pexrc_file_name=pexrc_file_name),
        ),
        "w",
    ) as fp:
        fp.write(
            "{pexrc_hash} *{pexrc_file_name}".format(
                pexrc_hash=pexrc_hash, pexrc_file_name=pexrc_file_name
            )
        )
    return "file:{mirror_dir}".format(mirror_dir=mirror_dir)


def test_pexrc_base_url(
    tmpdir,  # type: Tempdir
    pexrc_base_url,  # type: str
):
    # type: (...) -> None

    pex = tmpdir.join("pex")
    pex_root = tmpdir.join("pex-root")
    run_pex_command(
        args=[
            "--pex-root",
            pex_root,
            "cowsay",
            "psutil",
            "--rc",
            "--pexrc-base-url",
            pexrc_base_url,
            "-o",
            pex,
        ]
    ).assert_success()
    assert b"| psutil.Process(" in subprocess.check_output(
        args=[
            pex,
            "-c",
            dedent(
                """\
                import cowsay
                import psutil


                cowsay.tux(psutil.Process())
                """
            ),
        ]
    )
