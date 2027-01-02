"""Tests for state management (load_state, save_state, migration)."""

import pytest
import json
import tempfile
from pathlib import Path
from monitor import load_state, save_state, empty_state, STATE_VERSION, state_key


class TestStateManagement:
    """Tests for state persistence."""

    def test_load_state_creates_empty_if_not_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seen.json"
            state, existed = load_state(path)
            assert existed is False
            assert state == empty_state()

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seen.json"
            state = empty_state()
            state["seen"]["chilepaisminero:123"] = "2027-01-01T00:00:00"
            state["initialized_sources"] = ["chilepaisminero"]
            save_state(path, state)

            loaded, existed = load_state(path)
            assert existed is True
            assert loaded["seen"]["chilepaisminero:123"] == "2027-01-01T00:00:00"
            assert loaded["version"] == STATE_VERSION
            assert loaded["initialized_sources"] == ["chilepaisminero"]

    def test_state_pruning_keep_seen(self):
        """Test that state pruning keeps only the most recent KEEP_SEEN items."""
        from monitor import KEEP_SEEN
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seen.json"
            state = empty_state()
            # Add more items than KEEP_SEEN
            for i in range(KEEP_SEEN + 100):
                state["seen"][f"source:{i}"] = f"2027-01-{i%28+1:02d}T00:00:00"
            save_state(path, state)

            loaded, _ = load_state(path)
            assert len(loaded["seen"]) == KEEP_SEEN


class TestStateMigration:
    """Tests for state format migration (v1 -> v2)."""

    def test_migration_v1_to_v2(self):
        """Old v1 state had numeric keys for Chile País Minero."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seen.json"
            v1_state = {
                "version": 1,
                "seen": {"123": "2027-01-01", "456": "2027-01-02"},
                "initialized_sources": [],
            }
            path.write_text(json.dumps(v1_state))

            loaded, _ = load_state(path)
            assert loaded["version"] == STATE_VERSION
            assert "chilepaisminero:123" in loaded["seen"]
            assert "chilepaisminero:456" in loaded["seen"]
            assert "chilepaisminero" in loaded["initialized_sources"]

    def test_migration_mixed_keys(self):
        """Test migration with mixed v1 and v2 keys."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seen.json"
            mixed_state = {
                "version": 1,
                "seen": {
                    "123": "2027-01-01",  # v1 numeric
                    "chiletrabajos:456": "2027-01-02",  # v2 format
                },
                "initialized_sources": ["chiletrabajos"],
            }
            path.write_text(json.dumps(mixed_state))

            loaded, _ = load_state(path)
            assert loaded["version"] == STATE_VERSION
            assert "chilepaisminero:123" in loaded["seen"]
            assert "chiletrabajos:456" in loaded["seen"]
            assert "chilepaisminero" in loaded["initialized_sources"]
            assert "chiletrabajos" in loaded["initialized_sources"]


class TestStateKey:
    """Tests for state_key utility."""

    def test_state_key_format(self):
        assert state_key("chilepaisminero", "123") == "chilepaisminero:123"
        assert state_key("chiletrabajos", "abc") == "chiletrabajos:abc"
        assert state_key("linkedin", "12345") == "linkedin:12345"