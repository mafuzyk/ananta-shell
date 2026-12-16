"""Deterministic trusted-binary resolution for isolated unit tests.

Positive tests only need fake runners to receive fixed trusted paths.  This
fixture never inspects /usr, rejects non-default roots and any trusted_uid
other than 0 (so an overflow owner is never accepted), and fails closed for
unknown names.  Negative/security resolution tests patch the resolver
themselves and are intentionally not wrapped by this fixture.
"""
from contextlib import contextmanager
from unittest.mock import patch

TRUSTED_PATH = "/usr/bin:/bin"


@contextmanager
def synthetic_binaries(binaries, names, *, path=TRUSTED_PATH):
    names = tuple(names)
    if not names or len(set(names)) != len(names):
        raise ValueError("Use explicit, unique binary names.")
    if not all(
        isinstance(name, str)
        and name
        and name not in (".", "..")
        and "/" not in name
        and "\0" not in name
        for name in names
    ):
        raise ValueError("Use bare binary names.")
    if not isinstance(path, str) or not path:
        raise ValueError("Use a non-empty synthetic trusted path.")
    paths = {name: "/usr/bin/" + name for name in names}
    default_roots = tuple(binaries.DEFAULT_ROOTS)

    def default_call(roots, trusted_uid):
        if trusted_uid != 0:
            return False
        try:
            return tuple(roots) == default_roots
        except TypeError:
            return False

    def resolve(name, roots=binaries.DEFAULT_ROOTS, *, trusted_uid=0):
        if not default_call(roots, trusted_uid) or not isinstance(name, str):
            return None
        return paths.get(name)

    def is_trusted(path_value, expected_name=None,
                   roots=binaries.DEFAULT_ROOTS, *, trusted_uid=0):
        if not default_call(roots, trusted_uid) or not isinstance(path_value, str):
            return False
        if expected_name is None:
            return path_value in paths.values()
        if not isinstance(expected_name, str):
            return False
        return paths.get(expected_name) == path_value

    def trusted_path(roots=binaries.DEFAULT_ROOTS, *, trusted_uid=0):
        if not default_call(roots, trusted_uid):
            return ""
        return path

    with patch.object(binaries, "resolve", resolve), \
            patch.object(binaries, "is_trusted", is_trusted), \
            patch.object(binaries, "trusted_path", trusted_path):
        yield paths
