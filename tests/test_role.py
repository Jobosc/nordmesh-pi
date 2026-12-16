"""Unit tests for role.py: storing whether this device is a Meshnet host or client."""

import json
import os

import pytest

import role


class TestGetRole:
    def test_none_before_a_role_is_chosen(self):
        assert role.get_role() is None

    @pytest.mark.parametrize("chosen", ["host", "client"])
    def test_returns_stored_role(self, chosen):
        role.set_role(chosen)
        assert role.get_role() == chosen

    def test_unreadable_file_counts_as_not_chosen(self):
        os.makedirs(os.path.dirname(role.role_path()))
        with open(role.role_path(), "w") as f:
            f.write("{not json")
        assert role.get_role() is None

    @pytest.mark.parametrize("stored", [{"role": "admin"}, {}, ["host"], "host", None])
    def test_unexpected_content_counts_as_not_chosen(self, stored):
        os.makedirs(os.path.dirname(role.role_path()))
        with open(role.role_path(), "w") as f:
            json.dump(stored, f)
        assert role.get_role() is None


class TestSetRole:
    def test_creates_the_data_directory(self):
        assert not os.path.exists(os.path.dirname(role.role_path()))
        role.set_role("client")
        assert os.path.isfile(role.role_path())

    def test_role_can_be_changed(self):
        role.set_role("host")
        role.set_role("client")
        assert role.get_role() == "client"

    def test_leaves_no_temporary_file_behind(self):
        role.set_role("host")
        assert os.listdir(os.path.dirname(role.role_path())) == ["role.json"]

    @pytest.mark.parametrize("invalid", ["", "Host", "admin", "host "])
    def test_rejects_unknown_role(self, invalid):
        with pytest.raises(ValueError):
            role.set_role(invalid)

    def test_rejected_role_keeps_the_previous_one(self):
        role.set_role("host")
        with pytest.raises(ValueError):
            role.set_role("admin")
        assert role.get_role() == "host"


class TestRolePath:
    def test_follows_the_data_directory(self, tmp_path, monkeypatch):
        monkeypatch.setenv("NORDMESH_DATA_DIR", str(tmp_path / "elsewhere"))
        assert role.role_path() == str(tmp_path / "elsewhere" / "role.json")
