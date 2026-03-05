import pytest
from pathlib import Path


@pytest.fixture
def tmp_path_outputs(tmp_path):
    """Provides a tmp output base directory."""
    return tmp_path / "outputs"
