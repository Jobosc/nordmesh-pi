"""Unit tests for the connection log's background poller: start_poller, log_path."""

import os
from unittest.mock import patch

import pytest

import connection_log


class StopLoop(Exception):
    """Raised by the patched sleep to end the endless poll loop."""


def _run_loop(sleep_results):
    """Start the poller with a captured thread and run its loop in the test."""
    with patch("connection_log.threading.Thread") as thread, \
         patch("connection_log.time.sleep", side_effect=sleep_results) as sleep:
        connection_log.start_poller(30)
        with pytest.raises(StopLoop):
            thread.call_args.kwargs["target"]()
    return thread, sleep


class TestStartPoller:
    def test_starts_a_daemon_thread(self):
        with patch("connection_log.threading.Thread") as thread:
            connection_log.start_poller(30)
        assert thread.call_args.kwargs["daemon"] is True
        thread.return_value.start.assert_called_once_with()

    def test_polls_and_then_waits_for_the_interval(self):
        with patch("connection_log.poll_once") as poll_once:
            _, sleep = _run_loop([StopLoop])
        poll_once.assert_called_once_with()
        sleep.assert_called_once_with(30)

    def test_keeps_polling_after_a_failed_poll(self):
        with patch("connection_log.poll_once", side_effect=[RuntimeError("boom"), None]) as poll_once:
            _run_loop([None, StopLoop])
        assert poll_once.call_count == 2

    def test_does_not_poll_while_another_worker_holds_the_lock(self):
        with patch("connection_log._try_lock", return_value=None), \
             patch("connection_log.poll_once") as poll_once:
            _run_loop([StopLoop])
        poll_once.assert_not_called()

    def test_takes_the_lock_only_once(self):
        with patch("connection_log._try_lock", return_value=object()) as try_lock, \
             patch("connection_log.poll_once"):
            _run_loop([None, StopLoop])
        try_lock.assert_called_once()

    def test_lock_lives_in_the_data_directory(self):
        with patch("connection_log._try_lock", return_value=None) as try_lock:
            _run_loop([StopLoop])
        assert try_lock.call_args[0][0] == os.path.join(connection_log.data_dir(), "poller.lock")


class TestLogPath:
    def test_follows_the_data_directory(self, tmp_path, monkeypatch):
        monkeypatch.setenv("NORDMESH_DATA_DIR", str(tmp_path))
        assert connection_log.log_path() == str(tmp_path / "connection_log.json")

    def test_defaults_to_data_folder_in_the_app(self, monkeypatch):
        monkeypatch.delenv("NORDMESH_DATA_DIR")
        assert connection_log.log_path().endswith(os.path.join("data", "connection_log.json"))
