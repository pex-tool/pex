# Copyright 2021 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import

import os

from pex.common import temporary_dir
from testing import PY310, ensure_python_interpreter, run_pex_command


def test_resolve_python_requires_full_version():
    # type: () -> None

    # N.B.: Pandas 1.3.4 has `python_requires = >=3.7.1`.
    python310 = ensure_python_interpreter(PY310)
    with temporary_dir() as tmpdir:
        constraints_file = os.path.join(tmpdir, "constraints.txt")
        with open(constraints_file, "w") as fp:
            # pandas 1.3.4 wheels were compiled against numpy 1.x; so we need to keep that
            # constraint.
            fp.write("numpy<2")
        result = run_pex_command(
            python=python310,
            args=[
                "pandas==1.3.4",
                "--constraints",
                constraints_file,
                "--",
                "-c",
                "import pandas; print(pandas._version.get_versions()['version'])",
            ],
            quiet=True,
        )
    result.assert_success()
    assert "1.3.4" == result.output.strip()
