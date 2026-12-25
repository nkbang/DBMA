"""tests/test_telemetry_bible_thread_safety.py -- Verify thread-safety of
SearchTelemetry (core/search_telemetry.py) and BibleIndex (core/bible_index.py).

Regression test for the 2026-12-21 inspection finding: both classes held a
single sqlite3 connection created without check_same_thread=False, so any
cross-thread reuse raised sqlite3.ProgrammingError ("SQLite objects created
in a thread can only be used in that same thread"). Observed live in
logs/dbma_ui.log (2026-11-25): ui/pages/research.py search and ui/pages/
chat.py retrieval failed via HybridQueryProcessor.process -> record_query.

Fix: same pattern as core/search_cache.py::_L2SqliteCache (CW-05, 2026-09-29)
-- check_same_thread=False plus a threading.Lock serializing every connection
touch. Public signatures, schemas, TTL and cache semantics are unchanged.

These tests intentionally exercise concurrent access from multiple threads to
confirm the fix holds under load (mirrors tests/test_search_cache_thread_safety.py).
"""

import os
import sqlite3
import sys
import tempfile
import threading
import traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.bible_index import BibleIndex
from core.search_telemetry import SearchTelemetry


class ThreadResult:
    """Capture whether a thread succeeded or raised an exception."""

    def __init__(self) -> None:
        self.success = True
        self.exception = None

    def record_failure(self, exc):
        self.success = False
        self.exception = exc


def _run_threads(num_threads, target, ops_label):
    results = [ThreadResult() for _ in range(num_threads)]
    barrier = threading.Barrier(num_threads)

    def wrapper(idx):
        try:
            barrier.wait(timeout=10)
            target(idx)
        except Exception as exc:  # noqa: BLE001 - test harness
            results[idx].record_failure(exc)

    threads = [
        threading.Thread(target=wrapper, args=(i,)) for i in range(num_threads)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    failures = [r for r in results if not r.success]
    assert len(failures) == 0, (
        f"{len(failures)} thread(s) failed ({ops_label}):\n"
        + "\n".join(
            f"{type(r.exception).__name__}: {r.exception}\n"
            f"{traceback.format_exc()}"
            for r in failures
        )
    )


def test_check_same_thread_flag_present():
    """Both fixed modules must keep check_same_thread=False in source."""
    for rel in ("core/search_telemetry.py", "core/bible_index.py"):
        src = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
        assert "check_same_thread=False" in src, (
            f"{rel}: sqlite3.connect() must include check_same_thread=False"
        )
        assert "threading.Lock()" in src, f"{rel}: needs a Lock serializing _conn access"


def test_telemetry_concurrent_record_query_and_aggregates():
    """Concurrent record_query + aggregate reads must not raise and keep data intact."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "telemetry.db")
        tel = SearchTelemetry(db_path)

        num_threads = 8
        ops_per_thread = 50
        row_ids: list[list[int]] = [[] for _ in range(num_threads)]

        def worker(idx):
            for i in range(ops_per_thread):
                rid = tel.record_query(
                    query_text=f"thread-{idx}-op-{i}",
                    route="hybrid",
                    result_count=5,
                    candidate_count=5,
                    latency_ms=1.0,
                    merge_time_ms=0.5,
                    embedding_time_ms=0.2,
                    ann_time_ms=0.3,
                    cache_hit=False,
                )
                row_ids[idx].append(rid)
                if i % 10 == 0:
                    tel.record_click(rid, "TSU-X", 1)
                tel.success_rate()
                tel.click_through_rate(1)
                tel.summary()

        _run_threads(num_threads, worker, "SearchTelemetry concurrent")

        # Data integrity: every recorded row landed exactly once.
        conn = sqlite3.connect(db_path)
        try:
            total = conn.execute("SELECT COUNT(*) FROM search_query").fetchone()[0]
        finally:
            conn.close()
        assert total == num_threads * ops_per_thread, (
            f"expected {num_threads * ops_per_thread} rows, found {total}"
        )
        assert all(len(ids) == ops_per_thread for ids in row_ids)
        assert tel.success_rate() == 1.0
        assert tel.zero_hit_rate() == 0.0
        assert tel.avg_candidate_count() == 5.0
        tel.close()


def test_bible_index_concurrent_write_and_lookup():
    """Concurrent add_tsus/lookup/delete_document must not raise; postings stay intact."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "bible_index.db")
        index = BibleIndex(db_path)

        num_threads = 6
        tsus_per_thread = 20

        def worker(idx):
            tsus = [
                {
                    "tsu_id": f"TSU-T{idx}-{i}",
                    "document_id": f"DOC-T{idx}",
                    "verse_mapping": {"book_id": "ROM", "chapter": 8, "verse_start": 28},
                }
                for i in range(tsus_per_thread)
            ]
            added = index.add_tsus(tsus)
            assert added == tsus_per_thread * 3  # book + chapter + verse
            for key in ("Bible.Romans", "Bible.Romans.8", "Bible.Romans.8.28"):
                hits = index.lookup(key)
                assert hits, f"lookup({key}) returned nothing after add"

        _run_threads(num_threads, worker, "BibleIndex concurrent")

        # Data integrity: all tsu_ids visible under the book key after the race.
        conn = sqlite3.connect(db_path)
        try:
            rows = conn.execute(
                "SELECT DISTINCT tsu_id FROM bible_posting WHERE canonical_key = 'Bible.Romans'"
            ).fetchall()
        finally:
            conn.close()
        found = {r[0] for r in rows}
        expected = {
            f"TSU-T{idx}-{i}"
            for idx in range(num_threads)
            for i in range(tsus_per_thread)
        }
        assert found == expected, f"missing postings: {sorted(expected - found)[:5]}"

        # delete_document stays consistent under concurrency.
        index.delete_document("DOC-T0")
        assert "TSU-T0-0" not in index.lookup("Bible.Romans")
        index.close()


if __name__ == "__main__":
    test_check_same_thread_flag_present()
    print("PASS: check_same_thread flag present (telemetry + bible_index)")

    test_telemetry_concurrent_record_query_and_aggregates()
    print("PASS: telemetry concurrent record_query/aggregates (8 threads x 50 ops)")

    test_bible_index_concurrent_write_and_lookup()
    print("PASS: bible_index concurrent write/lookup/delete (6 threads x 20 tsus)")

    print("\nAll thread-safety tests passed.")