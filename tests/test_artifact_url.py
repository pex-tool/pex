# Copyright 2025 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import

import hashlib
from io import BytesIO

from pex import hashing
from pex.artifact_url import VCS, ArchiveScheme, Fingerprint, VCSScheme, parse_scheme
from pex.typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any


def test_parse_scheme():
    # type: () -> None

    assert "not a scheme" == parse_scheme("not a scheme")
    assert "gopher" == parse_scheme("gopher")

    assert ArchiveScheme.FTP == parse_scheme("ftp")
    assert ArchiveScheme.HTTP == parse_scheme("http")
    assert ArchiveScheme.HTTPS == parse_scheme("https")

    assert VCSScheme(VCS.Bazaar, "nfs") == parse_scheme("bzr+nfs")
    assert VCSScheme(VCS.Git, "file") == parse_scheme("git+file")
    assert VCSScheme(VCS.Mercurial, "http") == parse_scheme("hg+http")
    assert VCSScheme(VCS.Subversion, "https") == parse_scheme("svn+https")

    assert "cvs+https" == parse_scheme("cvs+https")


def assert_hash_eq(
    expected,  # type: Any
    actual,  # type: Any
):
    # type: (...) -> None
    assert expected == actual
    assert hash(expected) == hash(actual)


def test_issue_3356():
    # type: () -> None

    data = b"some wheel bytes"
    expected_hexdigest = hashlib.sha1(data).hexdigest()
    expected_fingerprint = Fingerprint(algorithm="sha1", hash=expected_hexdigest)

    assert_hash_eq(expected_fingerprint, Fingerprint.from_digest(hashing.Sha1(data)))
    assert_hash_eq(expected_fingerprint, Fingerprint.from_stream(BytesIO(data), algorithm="sha1"))
    assert_hash_eq(
        expected_fingerprint,
        Fingerprint.from_hashing_fingerprint(hashing.Sha1Fingerprint(expected_hexdigest)),
    )
