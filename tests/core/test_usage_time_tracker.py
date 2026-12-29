"""Unit tests for UsageTimeTracker state manager."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import pytest

from immersion_app.core.usage_time_tracker import UsageTimeTracker


@pytest.fixture
def empty_user_data():
    """Provide empty user data dict."""
    return {
        "usage_time": {
            "sessions": [],
            "total_seconds": 0,
            "last_activity_timestamp": "",
        }
    }


@pytest.fixture
def populated_user_data():
    """Provide user data with some usage sessions."""
    today = datetime.now()
    yesterday = today - timedelta(days=1)
    return {
        "usage_time": {
            "sessions": [
                {
                    "file_path": os.path.normcase(os.path.abspath("C:\\test\\book.pdf")),
                    "file_type": "pdf",
                    "start_time": yesterday.isoformat(),
                    "end_time": (yesterday + timedelta(minutes=30)).isoformat(),
                    "duration_seconds": 1800,
                    "metadata": {
                        "source_name": "book.pdf",
                        "start_location": "Page 1",
                        "end_location": "Page 10",
                    }
                },
                {
                    "file_path": os.path.normcase(os.path.abspath("C:\\test\\video.mp4")),
                    "file_type": "video",
                    "start_time": today.isoformat(),
                    "end_time": (today + timedelta(minutes=15)).isoformat(),
                    "duration_seconds": 900,
                    "metadata": {
                        "source_name": "video.mp4",
                        "start_location": "00:00:00",
                        "end_location": "00:15:00",
                    }
                },
            ],
            "total_seconds": 2700,
            "last_activity_timestamp": today.isoformat(),
        }
    }


class _Clock:
    """Time that passes only when told to."""

    def __init__(self):
        self.now = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=12)

    def __call__(self):
        return self.now

    def pass_time(self, seconds):
        self.now += timedelta(seconds=seconds)


def _tracker(user_data):
    clock = _Clock()
    tracker = UsageTimeTracker(user_data, clock)
    tracker.clock = clock
    return tracker


class TestUsageTimeTrackerInitialization:
    """Test UsageTimeTracker initialization."""

    def test_initialization_with_empty_user_data(self, empty_user_data):
        """Ensure usage_time section is created if missing."""
        tracker = _tracker(empty_user_data)
        assert "usage_time" in tracker._user_data
        assert "sessions" in tracker._user_data["usage_time"]
        assert "total_seconds" in tracker._user_data["usage_time"]
        assert "last_activity_timestamp" in tracker._user_data["usage_time"]

    def test_initialization_without_usage_time_section(self):
        """Ensure usage_time section is created when not present."""
        user_data = {}
        tracker = _tracker(user_data)
        assert "usage_time" in user_data
        assert isinstance(user_data["usage_time"]["sessions"], list)
        assert user_data["usage_time"]["total_seconds"] == 0

    def test_initialization_with_invalid_usage_data(self):
        """Handle invalid usage_time data gracefully."""
        user_data = {
            "usage_time": {
                "sessions": "invalid",  # Should be list
                "total_seconds": "invalid",  # Should be int
            }
        }
        tracker = _tracker(user_data)
        assert isinstance(user_data["usage_time"]["sessions"], list)
        assert isinstance(user_data["usage_time"]["total_seconds"], int)


class TestSessionTracking:
    """Test session tracking."""

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_session_start_on_document_loaded(self, mock_save, empty_user_data):
        """Verify session starts when document is loaded."""
        tracker = _tracker(empty_user_data)
        signal_spy = Mock()
        tracker.session_started.connect(signal_spy)

        tracker.on_document_loaded("C:\\test\\book.pdf", 100)

        signal_spy.assert_called_once()
        args = signal_spy.call_args[0]
        assert args[0] == "C:\\test\\book.pdf"
        assert args[1] == "pdf"
        assert tracker._session_start_time is not None

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_epub_session_is_typed_epub_and_records_page_metrics(self, mock_save, empty_user_data):
        tracker = _tracker(empty_user_data)
        signal_spy = Mock()
        tracker.session_started.connect(signal_spy)

        tracker.on_document_loaded("C:/test/libro.EPUB", 40)
        tracker.set_pdf_page_index(3)
        tracker.set_pdf_page_index(8)

        assert signal_spy.call_args[0][1] == "epub"
        assert tracker._current_file_type == "epub"
        assert tracker._start_page_index == 3
        assert tracker._current_page_index == 8

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_session_end_on_document_closed(self, mock_save, empty_user_data):
        """Verify session ends when document is closed."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)

        # Start session
        tracker.on_document_loaded("C:\\test\\book.pdf", 100)

        # Record some activity
        tracker.record_activity()
        tracker.clock.pass_time(30)
        tracker.record_activity()

        # End session
        signal_spy = Mock()
        tracker.session_ended.connect(signal_spy)
        tracker.on_document_closed()

        # Should have called save_user_data
        mock_save.assert_called()

        # Should have emitted session_ended signal
        signal_spy.assert_called_once()

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_video_session_tracking(self, mock_save, empty_user_data):
        """Test video session tracking."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)

        # Start video session
        tracker.on_video_loaded("C:\\test\\video.mp4")
        assert tracker._current_file_type == "video"

        # Record activity
        tracker.record_activity()
        tracker.clock.pass_time(60)

        # End session
        tracker.on_video_closed()
        mock_save.assert_called()

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_session_finalization_saves_data(self, mock_save, empty_user_data):
        """Verify session finalization persists data."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        signal_spy = Mock()
        tracker.session_ended.connect(signal_spy)

        tracker.on_document_loaded("C:\\test\\book.pdf")
        tracker.record_activity()
        tracker.clock.pass_time(60)
        tracker.finalize_current_session()

        signal_spy.assert_called_once()
        mock_save.assert_called_once()

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_no_save_without_activity(self, mock_save, empty_user_data):
        """Don't save session if no activity was recorded."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)

        tracker.on_document_loaded("C:\\test\\book.pdf")
        # Don't record any activity
        tracker.finalize_current_session()

        # Should not save if no activity
        mock_save.assert_not_called()


class TestActivityRecording:
    """Test activity recording."""

    def test_activity_only_when_focused(self, empty_user_data):
        """Activity should only be recorded when window is focused."""
        tracker = _tracker(empty_user_data)
        tracker.on_document_loaded("C:\\test\\book.pdf")

        # Not focused - no activity
        tracker.set_window_focused(False)
        tracker.record_activity()
        assert len(tracker._activity_buffer) == 0

        # Focused - activity recorded
        tracker.set_window_focused(True)
        tracker.record_activity()
        assert len(tracker._activity_buffer) == 1

    def test_activity_buffer_accumulation(self, empty_user_data):
        """Activity buffer should accumulate timestamps."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        tracker.on_document_loaded("C:\\test\\book.pdf")

        # Record multiple activities
        tracker.record_activity()
        tracker.record_activity()
        tracker.record_activity()

        assert len(tracker._activity_buffer) == 3

    def test_activity_buffer_cleared_on_session_end(self, empty_user_data):
        """Activity buffer should be cleared when session ends."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        tracker.on_document_loaded("C:\\test\\book.pdf")

        tracker.record_activity()
        assert len(tracker._activity_buffer) > 0

        # Start new session
        tracker.on_document_loaded("C:\\test\\other.pdf")
        assert len(tracker._activity_buffer) == 0


class TestDurationCalculation:
    """Time counts while the file is open, the window active, and something was touched in the last two minutes."""

    @pytest.fixture
    def tracker(self, empty_user_data):
        with patch("immersion_app.core.usage_time_tracker.save_user_data"):
            tracker = _tracker(empty_user_data)
            tracker.set_window_focused(True)
            tracker.on_document_loaded("book.pdf")
            yield tracker

    @staticmethod
    def _counted(tracker):
        tracker.finalize_current_session()
        return [session["duration_seconds"] for session in tracker._user_data["usage_time"]["sessions"]]

    @pytest.mark.parametrize("seconds, counted", [(3, []), (5, []), (6, [6]), (45, [45]), (100, [100])])
    def test_the_time_a_file_was_open_is_counted_and_a_glance_is_not(self, tracker, seconds, counted):
        tracker.record_activity()
        tracker.clock.pass_time(seconds)
        assert self._counted(tracker) == counted

    def test_activity_adds_nothing_of_its_own(self, tracker):
        for _ in range(10):
            tracker.clock.pass_time(20)
            tracker.record_activity()
        assert self._counted(tracker) == [200]

    def test_a_break_is_counted_for_two_minutes_only(self, tracker):
        tracker.clock.pass_time(30)
        tracker.record_activity()
        tracker.clock.pass_time(600)
        tracker.record_activity()  # before the timer has noticed
        tracker.clock.pass_time(10)
        assert self._counted(tracker) == [30 + 120 + 10]

    def test_time_in_other_windows_is_not_counted(self, tracker):
        tracker.record_activity()
        tracker.clock.pass_time(20)
        tracker.set_window_focused(False)
        tracker.clock.pass_time(40)
        tracker.set_window_focused(True)
        tracker.record_activity()
        tracker.clock.pass_time(15)
        tracker.set_window_focused(False)
        tracker.clock.pass_time(50)
        assert self._counted(tracker) == [35]

    def test_a_file_opened_in_the_background_counts_from_when_it_is_seen(self, empty_user_data):
        with patch("immersion_app.core.usage_time_tracker.save_user_data"):
            tracker = _tracker(empty_user_data)
            tracker.on_document_loaded("book.pdf")
            tracker.clock.pass_time(50)
            tracker.set_window_focused(True)
            tracker.record_activity()
            tracker.clock.pass_time(10)
            assert self._counted(tracker) == [10]


class TestStatisticsQueries:
    """Test statistics query methods."""

    def test_get_total_usage_seconds(self, populated_user_data):
        """Query total usage time."""
        tracker = _tracker(populated_user_data)
        total = tracker.get_total_usage_seconds()
        assert total == 2700

    def test_get_today_usage_seconds(self, populated_user_data):
        """Query today's usage time."""
        tracker = _tracker(populated_user_data)
        today_usage = tracker.get_today_usage_seconds()
        # Only the second session (video) is from today
        assert today_usage == 900

    def test_get_file_usage_seconds(self, populated_user_data):
        """Query usage time for a specific file."""
        tracker = _tracker(populated_user_data)
        pdf_usage = tracker.get_file_usage_seconds("C:\\test\\book.pdf")
        assert pdf_usage == 1800

    def test_get_file_usage_seconds_nonexistent_file(self, empty_user_data):
        """Query for nonexistent file should return 0."""
        tracker = _tracker(empty_user_data)
        usage = tracker.get_file_usage_seconds("C:\\nonexistent.pdf")
        assert usage == 0


class TestEdgeCases:
    """Test edge cases."""

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_rapid_file_switching(self, mock_save, empty_user_data):
        """Test rapid switching between files."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)

        # Load first file
        tracker.on_document_loaded("C:\\test\\book1.pdf")
        tracker.record_activity()

        # Then switch to the second file
        tracker.clock.pass_time(10)
        tracker.on_document_loaded("C:\\test\\book2.pdf")
        tracker.record_activity()

        # First session should have been finalized
        assert mock_save.call_count == 1

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_path_normalization(self, mock_save, empty_user_data):
        """Windows path case handling."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)

        # Load with different case
        tracker.on_document_loaded("C:\\Test\\Book.pdf")
        tracker.record_activity()
        tracker.clock.pass_time(60)
        tracker.finalize_current_session()

        # Query with different case should still work
        normalized = os.path.normcase(os.path.abspath("C:\\Test\\Book.pdf"))
        normalized_alt = os.path.normcase(os.path.abspath("c:\\test\\book.pdf"))

        # On Windows, these should be the same
        if os.name == "nt":
            assert normalized == normalized_alt
            usage = tracker.get_file_usage_seconds("c:\\test\\book.pdf")
            assert usage > 0

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_session_metadata(self, mock_save, empty_user_data, tmp_path):
        """Verify session metadata is correctly stored."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)

        tracker.on_document_loaded(str(tmp_path / "book.pdf"))
        tracker.set_pdf_page_index(0)
        tracker.set_pdf_page_index(4)
        tracker.update_location("Page 5")
        tracker.record_activity()
        tracker.clock.pass_time(60)
        tracker.finalize_current_session()

        session = empty_user_data["usage_time"]["sessions"][0]
        assert session["metadata"]["source_name"] == "book.pdf"
        assert session["metadata"]["start_location"] == "Page 1"
        assert session["metadata"]["end_location"] == "Page 5"
        assert session["metadata"]["start_page_index"] == 0
        assert session["metadata"]["end_page_index"] == 4
        assert session["metadata"]["pages_advanced"] == 4

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_video_session_metadata(self, mock_save, empty_user_data):
        """Verify machine-readable video session metrics are stored."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)

        tracker.on_video_loaded("C:\\test\\video.mp4")
        tracker.set_video_position_ms(0)
        tracker.set_video_position_ms(120000)
        tracker.record_activity()
        tracker.clock.pass_time(60)
        tracker.finalize_current_session()

        session = empty_user_data["usage_time"]["sessions"][0]
        assert session["metadata"]["start_position_ms"] == 0
        assert session["metadata"]["end_position_ms"] == 120000
        assert session["metadata"]["minutes_advanced"] == 2.0


class TestDataPersistence:
    """Test data structure and persistence."""

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_session_timestamp_format(self, mock_save, empty_user_data):
        """Ensure timestamps are ISO format."""
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        tracker.on_document_loaded("C:\\test\\book.pdf")
        tracker.record_activity()
        tracker.clock.pass_time(60)
        tracker.finalize_current_session()

        session = empty_user_data["usage_time"]["sessions"][0]

        # Should have valid ISO timestamps
        assert "start_time" in session
        assert "end_time" in session
        assert "elapsed_seconds" in session

        # Should be parseable as ISO datetime
        start = datetime.fromisoformat(session["start_time"])
        end = datetime.fromisoformat(session["end_time"])
        assert isinstance(start, datetime)
        assert isinstance(end, datetime)

    def test_loaded_data_compatibility(self, populated_user_data):
        """Ensure tracker works with pre-existing data."""
        tracker = _tracker(populated_user_data)

        # Should find pre-existing sessions
        total = tracker.get_total_usage_seconds()
        assert total == 2700

        # Should calculate today's usage correctly
        today_usage = tracker.get_today_usage_seconds()
        assert today_usage == 900


class TestIdleAndResume:
    """Regression tests for idle handling (tracking must resume after a break)."""

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_activity_after_idle_starts_new_segment(self, mock_save, empty_user_data):
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        tracker.on_document_loaded("C:\test\book.pdf")
        tracker.record_activity()

        # Simulate 3 minutes of idleness, then the inactivity check.
        tracker.clock.pass_time(180)
        tracker._check_inactivity()
        assert not tracker.is_currently_active()
        assert len(empty_user_data["usage_time"]["sessions"]) == 1

        # The user comes back: activity must count again on the same file.
        tracker.record_activity()
        assert tracker.is_currently_active()
        assert len(tracker._activity_buffer) == 1

        tracker.clock.pass_time(60)
        tracker.finalize_current_session()
        sessions = empty_user_data["usage_time"]["sessions"]
        assert len(sessions) == 2
        assert sessions[1]["file_path"] == sessions[0]["file_path"]

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_idle_segment_keeps_page_progress_continuous(self, mock_save, empty_user_data):
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        tracker.on_document_loaded("C:\test\book.pdf")
        tracker.set_pdf_page_index(2)
        tracker.record_activity()
        tracker.set_pdf_page_index(3)
        tracker.clock.pass_time(180)
        tracker._check_inactivity()

        tracker.set_pdf_page_index(5)
        tracker.record_activity()
        tracker.clock.pass_time(60)
        tracker.finalize_current_session()

        first, second = empty_user_data["usage_time"]["sessions"]
        assert (first["metadata"]["start_page_index"], first["metadata"]["end_page_index"]) == (2, 3)
        assert (second["metadata"]["start_page_index"], second["metadata"]["end_page_index"]) == (3, 5)

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_restored_page_is_not_counted_as_progress(self, mock_save, empty_user_data):
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        tracker.on_document_loaded("C:\test\book.pdf")
        tracker.set_pdf_page_index(40)  # reopened at a saved position
        tracker.record_activity()
        tracker.clock.pass_time(60)
        tracker.finalize_current_session()

        metadata = empty_user_data["usage_time"]["sessions"][0]["metadata"]
        assert metadata["start_page_index"] == 40
        assert metadata["pages_advanced"] == 0

    def test_no_activity_without_open_file(self, empty_user_data):
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        tracker.record_activity()
        assert tracker._activity_buffer == []
        assert not tracker.is_currently_active()

    def test_losing_focus_marks_idle_immediately(self, empty_user_data):
        tracker = _tracker(empty_user_data)
        statuses = []
        tracker.active_status_changed.connect(statuses.append)
        tracker.set_window_focused(True)
        tracker.on_document_loaded("C:\test\book.pdf")
        tracker.record_activity()
        tracker.set_window_focused(False)
        assert statuses == [True, False]


class TestMidnightSplit:
    """Time is credited to the calendar day it happened on."""

    @patch("immersion_app.core.usage_time_tracker.save_user_data")
    def test_segment_spanning_midnight_is_split(self, mock_save, empty_user_data):
        tracker = _tracker(empty_user_data)
        tracker.set_window_focused(True)
        midnight = datetime.combine(tracker.clock().date(), datetime.min.time())
        tracker.clock.now = midnight - timedelta(minutes=3)
        tracker.on_document_loaded("book.pdf")
        for _ in range(12):
            tracker.clock.pass_time(30)
            tracker.record_activity()
        tracker.finalize_current_session()

        sessions = empty_user_data["usage_time"]["sessions"]
        assert len(sessions) == 2
        assert [s["duration_seconds"] for s in sessions] == [180, 180]
        assert datetime.fromisoformat(sessions[0]["start_time"]).date() == (midnight - timedelta(days=1)).date()
        assert datetime.fromisoformat(sessions[1]["start_time"]).date() == midnight.date()
        assert empty_user_data["usage_time"]["total_seconds"] == 360


@patch("immersion_app.core.usage_time_tracker.save_user_data")
class TestScreenMiner:
    """The game or video is in another window, so the focus doesn't matter and idle time is longer."""

    def test_time_counts_after_each_capture(self, _save, empty_user_data):
        tracker = _tracker(empty_user_data)
        clock = tracker.clock
        tracker.set_window_focused(False)
        tracker.on_screen_started("Zelda")
        for minutes in (4, 9, 30):  # the last one comes after a break
            clock.pass_time(minutes * 60)
            tracker._check_inactivity()
            tracker.record_activity()
        clock.pass_time(3 * 60)
        tracker.finalize_current_session()
        sessions = empty_user_data["usage_time"]["sessions"]
        assert [session["duration_seconds"] // 60 for session in sessions] == [23, 3]
        assert {session["file_type"] for session in sessions} == {"screen"}
        assert sessions[0]["metadata"]["source_name"] == "Zelda"

    def test_the_idle_time_can_be_changed(self, _save, empty_user_data):
        tracker = _tracker(empty_user_data)
        clock = tracker.clock
        tracker.screen_idle_minutes = 5
        tracker.on_screen_started("")
        tracker.record_activity()
        clock.pass_time(3600)
        tracker.finalize_current_session()
        session = empty_user_data["usage_time"]["sessions"][0]
        assert (session["duration_seconds"], session["metadata"]["source_name"]) == (300, "Screen Miner")

    def test_only_opening_it_counts_nothing(self, _save, empty_user_data):
        tracker = _tracker(empty_user_data)
        clock = tracker.clock
        tracker.on_screen_started("")
        clock.pass_time(3600)
        tracker.finalize_current_session()
        assert empty_user_data["usage_time"]["sessions"] == []

    def test_a_book_opened_afterwards_needs_the_focus_again(self, _save, empty_user_data):
        tracker = _tracker(empty_user_data)
        tracker.on_screen_started("")
        tracker.on_document_loaded("/tmp/book.pdf")
        tracker.record_activity()
        assert not tracker.is_currently_active()


@patch("immersion_app.core.usage_time_tracker.save_user_data")
class TestTimeForTheLog:
    def _reader(self, user_data):
        tracker = _tracker(user_data)
        clock = tracker.clock
        recorded = []
        tracker.time_recorded.connect(lambda session, pages: recorded.append((session, pages)))
        tracker.set_window_focused(True)
        tracker.on_document_loaded("/tmp/book.pdf")
        tracker.set_pdf_page_index(4)
        return tracker, clock, recorded

    def test_pages_that_were_only_passed_are_not_read(self, _save, empty_user_data):
        tracker, clock, recorded = self._reader(empty_user_data)
        for page, seconds in ((5, 60), (6, 2), (7, 2), (8, 30)):
            clock.pass_time(seconds)
            tracker.set_pdf_page_index(page)
            tracker.record_activity()
        clock.pass_time(5)
        tracker.finalize_current_session()
        assert [pages for _session, pages in recorded] == [[5, 8]]

    def test_a_page_counts_once_across_checkpoints(self, _save, empty_user_data):
        tracker, clock, recorded = self._reader(empty_user_data)
        tracker.record_activity()
        for _ in range(2):
            clock.pass_time(30)
            tracker.checkpoint()
        assert [(session["duration_seconds"], pages) for session, pages in recorded] == [(30, [5]), (30, [])]
        assert tracker.is_currently_active()

    def test_time_belongs_to_the_language_learned_then(self, _save, empty_user_data):
        tracker, clock, recorded = self._reader(empty_user_data)
        tracker.set_language("es")
        tracker.record_activity()
        clock.pass_time(30)
        tracker.set_language("ja")
        clock.pass_time(40)
        tracker.finalize_current_session()
        assert [(session["language"], session["duration_seconds"]) for session, _pages in recorded] == [("es", 30), ("ja", 40)]
