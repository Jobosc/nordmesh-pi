"""Unit tests for nordvpn.py install_nordvpn."""

from unittest.mock import patch

import nordvpn


class TestInstallNordvpn:
    def test_success(self):
        with patch("nordvpn._run", return_value=(0, "done", "")):
            assert nordvpn.install_nordvpn() == (True, "NordVPN installed successfully.")

    def test_runs_the_official_installer_without_prompts(self):
        with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
            nordvpn.install_nordvpn()
        command = mock_run.call_args[0][0]
        assert command[:2] == ["bash", "-c"]
        assert "https://downloads.nordcdn.com/apps/linux/install.sh" in command[2]
        assert "--nordaccount" in command[2]

    def test_allows_time_for_the_download(self):
        with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
            nordvpn.install_nordvpn()
        assert mock_run.call_args.kwargs["timeout"] >= 120

    def test_failure_reports_stderr(self):
        with patch("nordvpn._run", return_value=(1, "", "no network")):
            assert nordvpn.install_nordvpn() == (False, "Installation failed: no network")

    def test_failure_falls_back_to_stdout(self):
        with patch("nordvpn._run", return_value=(1, "unsupported distribution", "")):
            ok, msg = nordvpn.install_nordvpn()
        assert ok is False
        assert "unsupported distribution" in msg
