# Copyright 2022 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import

import functools
import hashlib
import json
import os
import sys
from textwrap import dedent

from pex import vendor
from pex.dist_metadata import Requirement
from pex.enum import Enum
from pex.pep_440 import Version
from pex.targets import LocalInterpreter, Target
from pex.third_party.packaging.specifiers import SpecifierSet
from pex.typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from typing import Iterable, Iterator, Optional, Tuple, Union


@functools.total_ordering
class PipVersionValue(Enum.Value):
    @classmethod
    def _iter_values(cls):
        # type: () -> Iterator[PipVersionValue]
        return cast("Iterator[PipVersionValue]", super(PipVersionValue, cls)._iter_values())

    @classmethod
    def overridden(cls):
        # type: () -> Optional[PipVersionValue]
        if not hasattr(cls, "_overridden"):
            setattr(cls, "_overridden", None)

            # We make an affordance for CI with a purposefully undocumented PEX env var.
            overriden_value = os.environ.get("_PEX_PIP_VERSION")
            if overriden_value:
                for version in cls._iter_values():
                    if version.value == overriden_value:
                        setattr(cls, "_overridden", version)
                        break
        return cast("Optional[PipVersionValue]", getattr(cls, "_overridden"))

    @staticmethod
    def _to_requirement(
        project_name,  # type: str
        project_version=None,  # type: Optional[Union[str, Version]]
    ):
        # type: (...) -> Requirement

        if not project_version:
            return Requirement.parse(project_name)

        return Requirement.parse(
            "{project_name}=={project_version}".format(
                project_name=project_name, project_version=project_version
            )
        )

    def __init__(
        self,
        version,  # type: str
        setuptools_version=None,  # type: Optional[str]
        wheel_version=None,  # type: Optional[str]
        requires_python=None,  # type: Optional[str]
        name=None,  # type: Optional[str]
        requirement=None,  # type: Optional[str]
        setuptools_requirement=None,  # type: Optional[str]
        hidden=False,  # type: bool
        available=True,  # type: bool
    ):
        # type: (...) -> None
        super(PipVersionValue, self).__init__(name or version, enum_type=PipVersionValue)

        self._version = version
        self._requirement = requirement
        self._requires_python = requires_python

        self.setuptools_version = setuptools_version
        self.setuptools_requirement = (
            Requirement.parse(setuptools_requirement)
            if setuptools_requirement
            else self._to_requirement("setuptools", setuptools_version)
        )
        self.wheel_version = wheel_version
        self.wheel_requirement = self._to_requirement("wheel", wheel_version)
        self.hidden = hidden
        self.available = available

    def cache_dir_name(self):
        # type: () -> str
        return self.value

    @property
    def version(self):
        # type: () -> Version
        return Version(self._version)

    @property
    def requires_python(self):
        # type: () -> Optional[SpecifierSet]
        return SpecifierSet(self._requires_python) if self._requires_python else None

    @property
    def requirement(self):
        # type: () -> Requirement
        return (
            Requirement.parse(self._requirement)
            if self._requirement
            else self._to_requirement("pip", self.version)
        )

    @property
    def requirements(self):
        # type: () -> Tuple[Requirement, ...]
        return self.requirement, self.setuptools_requirement, self.wheel_requirement

    @property
    def build_system_requires(self):
        # type: () -> Tuple[Requirement, ...]
        return ()

    def requires_python_applies(self, target=None):
        # type: (Optional[Union[Version, Target]]) -> bool
        if not self.requires_python:
            return True

        if isinstance(target, Version):
            return str(target) in self.requires_python

        return LocalInterpreter.create(
            interpreter=target.get_interpreter() if target else None
        ).requires_python_applies(requires_python=self.requires_python, source=self.requirement)

    def __lt__(self, other):
        if not isinstance(other, PipVersionValue):
            return NotImplemented
        return self.version < other.version

    def __ge__(self, other):
        if not isinstance(other, PipVersionValue):
            return NotImplemented
        return self.version >= other.version


class LatestPipVersion(object):
    def __get__(self, obj, objtype=None):
        # type: (...) -> PipVersionValue
        if not hasattr(self, "_latest"):
            self._latest = max(
                (version for version in PipVersionValue._iter_values() if not version.hidden),
                key=lambda pv: pv.version,
            )
        return self._latest


class LatestCompatiblePipVersion(object):
    def __get__(self, obj, objtype=None):
        # type: (...) -> PipVersionValue
        if not hasattr(self, "_latest_compatible"):
            self._latest_compatible = PipVersion.latest_compatible()
        return self._latest_compatible


class DefaultPipVersion(object):
    def __init__(self, preferred):
        # type: (Iterable[PipVersionValue]) -> None
        self._preferred = preferred

    def __get__(self, obj, objtype=None):
        # type: (...) -> PipVersionValue
        if not hasattr(self, "_default"):
            current_version = Version(".".join(map(str, sys.version_info[:3])))
            overridden = PipVersionValue.overridden()
            preferred_versions = [overridden] if overridden is not None else self._preferred
            for preferred_version in preferred_versions:
                if preferred_version.requires_python_applies(current_version):
                    self._default = preferred_version
                    break
            if not hasattr(self, "_default"):
                applicable_versions = tuple(
                    version
                    for version in PipVersionValue._iter_values()
                    if not version.hidden and version.requires_python_applies(current_version)
                )
                if not applicable_versions:
                    raise ValueError(
                        dedent(
                            """\
                            No version of Pip supported by Pex works with {python}.
                            The supported Pip versions are:
                            {versions}
                            """
                        ).format(
                            python=sys.executable,
                            versions=", ".join(
                                version.value
                                for version in PipVersionValue._iter_values()
                                if not version.hidden
                            ),
                        )
                    )
                self._default = max(applicable_versions, key=lambda pv: pv.version)
        return self._default


class Adhoc(PipVersionValue):
    def __init__(self):
        super(Adhoc, self).__init__(
            name="adhoc",
            version="99",
            setuptools_version="",
            wheel_version="",
            hidden=True,
        )
        self._adhoc_requirement = None  # type: Optional[Requirement]

    def cache_dir_name(self):
        # type: () -> str
        return "adhoc-{fingerprint}".format(
            fingerprint=hashlib.sha1(str(self.requirement).encode("utf-8")).hexdigest()
        )

    @property
    def version(self):
        # type: () -> Version
        return Version(os.environ.get("_PEX_PIP_ADHOC_VERSION", self._version))

    @property
    def requires_python(self):
        # type: () -> Optional[SpecifierSet]
        raw_requires_python = os.environ.get("_PEX_PIP_ADHOC_REQUIRES_PYTHON")
        if raw_requires_python:
            return SpecifierSet(raw_requires_python)
        return None

    @property
    def requirement(self):
        # type: () -> Requirement

        if self._adhoc_requirement is None:
            requirement = os.environ.get("_PEX_PIP_ADHOC_REQUIREMENT")
            if not requirement:
                raise ValueError(
                    "You must set a value for the _PEX_PIP_ADHOC_REQUIREMENT environment variable "
                    "to use an adhoc Pip version."
                )
            self._adhoc_requirement = Requirement.parse(requirement)
        return self._adhoc_requirement

    @property
    def build_system_requires(self):
        # type: () -> Tuple[Requirement, ...]
        build_system_requires = os.environ.get("_PEX_PIP_ADHOC_BUILD_SYSTEM_REQUIRES")
        if not build_system_requires:
            return ()
        return tuple(Requirement.parse(req) for req in json.loads(build_system_requires))


class PipVersion(Enum["PipVersionValue"]):
    @classmethod
    def values(cls):
        # type: () -> Tuple[PipVersionValue, ...]
        if cls._values is None:
            cls._values = tuple(
                version
                for version in PipVersionValue._iter_values()
                if version is PipVersionValue.overridden() or not version.hidden
            )
        return cls._values

    @classmethod
    def latest_compatible(cls, target=None):
        # type: (Optional[Union[Version, Target]]) -> PipVersionValue
        return max(value for value in cls.values() if value.requires_python_applies(target=target))

    v20_3_4_patched = PipVersionValue(
        name="20.3.4-patched",
        version="20.3.4+patched",
        requirement=vendor.PIP_SPEC.requirement,
        setuptools_version="44.0.0+3acb925dd708430aeaf197ea53ac8a752f7c1863",
        setuptools_requirement="setuptools",
        wheel_version="0.37.1",
        requires_python="<3.12",
        available=vendor.PIP_SPEC.exists,
    )

    v22_2_2 = PipVersionValue(
        version="22.2.2",
        setuptools_version="65.3.0",
        wheel_version="0.37.1",
        requires_python=">=3.7,<3.12",
    )

    v22_3 = PipVersionValue(
        version="22.3",
        setuptools_version="65.5.0",
        wheel_version="0.37.1",
        requires_python=">=3.7,<3.12",
    )

    v22_3_1 = PipVersionValue(
        version="22.3.1",
        setuptools_version="65.5.1",
        wheel_version="0.37.1",
        requires_python=">=3.7,<3.12",
    )

    v23_0 = PipVersionValue(
        version="23.0",
        setuptools_version="67.2.0",
        wheel_version="0.38.4",
        requires_python=">=3.7,<3.12",
    )

    v23_0_1 = PipVersionValue(
        version="23.0.1",
        setuptools_version="67.4.0",
        wheel_version="0.38.4",
        requires_python=">=3.7,<3.12",
    )

    v23_1 = PipVersionValue(
        version="23.1",
        setuptools_version="67.6.1",
        wheel_version="0.40.0",
        requires_python=">=3.7,<3.12",
    )

    v23_1_1 = PipVersionValue(
        version="23.1.1",
        setuptools_version="67.7.1",
        wheel_version="0.40.0",
        requires_python=">=3.7,<3.12",
    )

    v23_1_2 = PipVersionValue(
        version="23.1.2",
        setuptools_version="67.7.2",
        wheel_version="0.40.0",
        requires_python=">=3.7,<3.12",
    )

    v23_2 = PipVersionValue(
        version="23.2",
        setuptools_version="68.0.0",
        wheel_version="0.40.0",
        requires_python=">=3.7,<3.13",
    )

    v23_3_1 = PipVersionValue(
        version="23.3.1",
        # N.B.: The setuptools 68.2.2 release was available on 10/21/2023 (the Pip 23.3.1 release
        # date) but 68.0.0 is the last setuptools version to support 3.7.
        setuptools_version="68.0.0",
        wheel_version="0.41.2",
        requires_python=">=3.7,<3.13",
    )

    v23_3_2 = PipVersionValue(
        version="23.3.2",
        # N.B.: The setuptools 69.0.2 release was available on 12/17/2023 (the Pip 23.3.2 release
        # date) but 68.0.0 is the last setuptools version to support 3.7.
        setuptools_version="68.0.0",
        wheel_version="0.42.0",
        requires_python=">=3.7,<3.13",
    )

    v24_0 = PipVersionValue(
        version="24.0",
        # N.B.: The setuptools 69.0.3 release was available on 2/03/2024 (the Pip 24.0 release
        # date) but 68.0.0 is the last setuptools version to support 3.7.
        setuptools_version="68.0.0",
        wheel_version="0.42.0",
        requires_python=">=3.7,<3.13",
    )

    v24_1 = PipVersionValue(
        version="24.1",
        setuptools_version="70.1.0",
        wheel_version="0.43.0",
        requires_python=">=3.8,<3.15",
    )

    v24_1_1 = PipVersionValue(
        version="24.1.1",
        setuptools_version="70.1.1",
        wheel_version="0.43.0",
        requires_python=">=3.8,<3.15",
    )

    v24_1_2 = PipVersionValue(
        version="24.1.2",
        setuptools_version="70.2.0",
        wheel_version="0.43.0",
        requires_python=">=3.8,<3.15",
    )

    v24_2 = PipVersionValue(
        version="24.2",
        setuptools_version="71.1.0",
        wheel_version="0.43.0",
        requires_python=">=3.8,<3.15",
    )

    v24_3 = PipVersionValue(
        version="24.3",
        setuptools_version="75.2.0",
        wheel_version="0.44.0",
        requires_python=">=3.8,<3.15",
    )

    v24_3_1 = PipVersionValue(
        version="24.3.1",
        setuptools_version="75.2.0",
        wheel_version="0.44.0",
        requires_python=">=3.8,<3.15",
    )

    v25_0 = PipVersionValue(
        version="25.0",
        # N.B.: The setuptools 75.8.0 release was available on 1/26/2025 (the Pip 25.0 release
        # date) but 75.3.0 is the last setuptools version to support 3.8.
        setuptools_version="75.3.0",
        wheel_version="0.45.1",
        requires_python=">=3.8,<3.15",
    )

    v25_0_1 = PipVersionValue(
        version="25.0.1",
        # N.B.: The setuptools 75.8.0 release was available on 2/9/2025 (the Pip 25.0.1 release
        # date) but 75.3.0 is the last setuptools version to support 3.8.
        setuptools_version="75.3.0",
        wheel_version="0.45.1",
        requires_python=">=3.8,<3.15",
    )

    v25_1 = PipVersionValue(
        version="25.1",
        setuptools_version="79.0.1",
        wheel_version="0.45.1",
        requires_python=">=3.9,<3.15",
    )

    v25_1_1 = PipVersionValue(
        version="25.1.1",
        setuptools_version="80.2.0",
        wheel_version="0.45.1",
        requires_python=">=3.9,<3.15",
    )

    v25_2 = PipVersionValue(
        version="25.2",
        setuptools_version="80.9.0",
        wheel_version="0.45.1",
        requires_python=">=3.9,<3.17",
    )

    v25_3 = PipVersionValue(
        version="25.3",
        setuptools_version="80.9.0",
        wheel_version="0.45.1",
        requires_python=">=3.9,<3.17",
    )

    v26_0 = PipVersionValue(
        version="26.0",
        setuptools_version="80.10.2",
        wheel_version="0.46.3",
        requires_python=">=3.9,<3.17",
    )

    v26_0_1 = PipVersionValue(
        version="26.0.1",
        setuptools_version="80.10.2",
        wheel_version="0.46.3",
        requires_python=">=3.9,<3.17",
    )

    v26_1 = PipVersionValue(
        version="26.1",
        setuptools_version="82.0.1",
        wheel_version="0.47.0",
        requires_python=">=3.10,<3.17",
    )

    v26_1_1 = PipVersionValue(
        version="26.1.1",
        setuptools_version="82.0.1",
        wheel_version="0.47.0",
        requires_python=">=3.10,<3.17",
    )

    v26_1_2 = PipVersionValue(
        version="26.1.2",
        setuptools_version="82.0.1",
        wheel_version="0.47.0",
        requires_python=">=3.10,<3.17",
    )

    v26_2 = PipVersionValue(
        version="26.2",
        setuptools_version="83.0.0",
        wheel_version="0.47.0",
        requires_python=">=3.10,<3.17",
    )

    v26_2_1 = PipVersionValue(
        version="26.2.1",
        setuptools_version="83.0.0",
        wheel_version="0.47.0",
        requires_python=">=3.10,<3.17",
    )

    v26_2_2 = PipVersionValue(
        version="26.2.2",
        setuptools_version="84.2.0",
        wheel_version="0.48.0",
        requires_python=">=3.10,<3.17",
    )

    v26_3 = PipVersionValue(
        version="26.3",
        setuptools_version="84.2.1",
        wheel_version="0.48.0",
        requires_python=">=3.10,<3.17",
    )

    v26_3_1 = PipVersionValue(
        version="26.3.1",
        setuptools_version="84.2.1",
        wheel_version="0.48.0",
        requires_python=">=3.10,<3.17",
    )

    ADHOC = Adhoc()

    VENDORED = v20_3_4_patched
    LATEST = LatestPipVersion()
    LATEST_COMPATIBLE = LatestCompatiblePipVersion()
    DEFAULT = DefaultPipVersion(
        preferred=(
            VENDORED,  # Default for Python 3.11 and older.
            v23_2,  # First to support 3.12.
            v24_1,  # First with 3.8 lower bound and first to support 3.14.
            v25_1,  # First with 3.9 lower bound.
            v26_1,  # First with 3.10 lower bound.
        )
    )


PipVersion.seal()
