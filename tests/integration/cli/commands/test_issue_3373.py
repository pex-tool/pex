# Copyright 2026 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import

from typing import Optional

from pex import toml
from pex.compatibility import string
from pex.pep_503 import ProjectName
from pex.resolve.lockfile import json_codec
from pex.third_party.packaging.markers import Marker
from pex.typing import TYPE_CHECKING
from testing.cli import run_pex3
from testing.pytest_utils.tmp import Tempdir

if TYPE_CHECKING:
    from typing import Any, Dict, Optional, Text


def assert_valid_toml(value):
    # type: (Text) -> Dict[str, Any]

    table = toml.loads(value)
    assert isinstance(table, dict)
    assert all(isinstance(key, string) for key in table)
    return table


def extract_extra(marker):
    # type: (Marker) -> Optional[str]

    for expression in marker._markers:
        if isinstance(expression, string):
            continue

        try:
            components = iter(expression)
        except TypeError:
            return None
        all_components = set(str(component) for component in components)
        if len(all_components) < 3:
            continue
        if "extra" not in all_components:
            continue

        all_components.remove("extra")
        all_components.discard("==")
        all_components.discard("!=")
        all_components.discard("in")
        all_components.discard("not")

        assert len(all_components) == 1
        # N.B.: This will either be an extra name (`==`, `!=`) or a list of extra names
        # stringified (`in`, `not in`)
        return all_components.pop()
    return None


def test_elide_extras(tmpdir):
    # type: (Tempdir) -> None

    pex_lock_file = tmpdir.join("lock.json")
    run_pex3(
        "lock",
        "create",
        "--style",
        "universal",
        "--interpreter-constraint",
        ">=3.11",
        "uvicorn[standard]==0.58",
        "-o",
        pex_lock_file,
    ).assert_success()

    pex_lock = json_codec.load(pex_lock_file)
    assert len(pex_lock.locked_resolves) == 1
    locked_resolve = pex_lock.locked_resolves[0]
    locked_requirements_by_name = {
        locked_requirement.pin.project_name: locked_requirement
        for locked_requirement in locked_resolve.locked_requirements
    }
    uvicorn = locked_requirements_by_name[ProjectName("uvicorn")]
    uvicorn_requirements_by_project_name = {
        dist.project_name: dist for dist in uvicorn.requires_dists
    }
    uvloop_requirement = uvicorn_requirements_by_project_name[ProjectName("uvloop")]
    assert uvloop_requirement.marker is not None
    assert "standard" == extract_extra(uvloop_requirement.marker)

    pylock_file = tmpdir.join("pylock.toml")
    run_pex3(
        "lock", "export", "--format", "pep-751", "-o", pylock_file, pex_lock_file
    ).assert_success()

    with open(pylock_file) as fp:
        pylock = assert_valid_toml(fp.read())
    packages_by_name = {package["name"]: package for package in pylock["packages"]}
    uvloop = packages_by_name["uvloop"]

    # N.B.: uvloop has platform markers as well as an extra marker in the original lock; the extra
    # marker should be elided now.
    assert extract_extra(Marker(uvloop["marker"])) is None
