import pytest

from apps.security.keys import load_private_key


@pytest.fixture
def key_dir(tmp_path, settings):
    settings.JWT_KEY_DIR = str(tmp_path / "keys")
    yield tmp_path / "keys"
    load_private_key.cache_clear()
