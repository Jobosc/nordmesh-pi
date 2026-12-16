import os

import pytest

# Importing the app would otherwise start the connection-log poller, which
# shells out to nordvpn and writes to data/ in the background during tests.
os.environ["NORDMESH_DISABLE_POLLER"] = "1"


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Keep the stored role and connection log out of the real data/ folder."""
    monkeypatch.setenv("NORDMESH_DATA_DIR", str(tmp_path / "data"))
