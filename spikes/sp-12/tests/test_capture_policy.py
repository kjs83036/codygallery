"""합성 작품 7일/24시간 및 늦은 캡처 작업의 일관성 회귀."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from capture_policy import (AUTO_SECONDS, MANUAL_SECONDS, CaptureCoordinator,
                            CaptureRejected, DEFAULT_IMAGE)


IMAGE_A = "a" * 64 + ".webp"
IMAGE_B = "b" * 64 + ".webp"


class CapturePolicyTests(unittest.TestCase):
    def setUp(self):
        self.coordinator = CaptureCoordinator()
        self.coordinator.create("work-a", "owner-a", "https://example.invalid/a")

    def test_auto_at_exact_seven_day_boundary_after_failure(self):
        job = self.coordinator.reserve("work-a", mode="auto", now=0)
        self.assertFalse(self.coordinator.finish(job, result_key=None))
        self.assertEqual(self.coordinator.get("work-a").image_key, DEFAULT_IMAGE)
        with self.assertRaisesRegex(CaptureRejected, "interval_not_reached"):
            self.coordinator.reserve("work-a", mode="auto", now=AUTO_SECONDS - 1)
        next_job = self.coordinator.reserve("work-a", mode="auto", now=AUTO_SECONDS)
        self.assertTrue(self.coordinator.finish(next_job, result_key=IMAGE_A))
        self.assertEqual(self.coordinator.get("work-a").image_key, IMAGE_A)

    def test_manual_auth_and_exact_24h_boundary(self):
        with self.assertRaisesRegex(CaptureRejected, "not_owner"):
            self.coordinator.reserve("work-a", mode="manual", now=0, actor_id="owner-b")
        first = self.coordinator.reserve("work-a", mode="manual", now=0, actor_id="owner-a")
        self.assertTrue(self.coordinator.finish(first, result_key=IMAGE_A))
        with self.assertRaisesRegex(CaptureRejected, "interval_not_reached"):
            self.coordinator.reserve("work-a", mode="manual", now=MANUAL_SECONDS - 1,
                                     actor_id="owner-a")
        job = self.coordinator.reserve("work-a", mode="manual", now=MANUAL_SECONDS,
                                       actor_id="owner-a")
        self.assertTrue(self.coordinator.finish(job, result_key=IMAGE_B))

    def test_url_change_keeps_manual_limit_and_discards_stale_capture(self):
        first = self.coordinator.reserve("work-a", mode="manual", now=0, actor_id="owner-a")
        self.coordinator.update("work-a", url="https://example.invalid/new")
        self.assertFalse(self.coordinator.finish(first, result_key=IMAGE_A))
        self.assertEqual(self.coordinator.get("work-a").image_key, DEFAULT_IMAGE)
        with self.assertRaisesRegex(CaptureRejected, "interval_not_reached"):
            self.coordinator.reserve("work-a", mode="manual", now=1, actor_id="owner-a")
        next_job = self.coordinator.reserve("work-a", mode="auto", now=1)
        self.assertEqual(next_job.url, "https://example.invalid/new")
        self.assertTrue(self.coordinator.finish(next_job, result_key=IMAGE_B))

    def test_upload_priority_and_late_completion(self):
        job = self.coordinator.reserve("work-a", mode="auto", now=0)
        self.coordinator.update("work-a", upload=IMAGE_B)
        self.assertFalse(self.coordinator.finish(job, result_key=IMAGE_A))
        self.assertEqual(self.coordinator.get("work-a").image_key, IMAGE_B)
        with self.assertRaisesRegex(CaptureRejected, "not_eligible"):
            self.coordinator.reserve("work-a", mode="auto", now=AUTO_SECONDS)

    def test_remove_uploaded_image_does_not_revive_old_capture(self):
        first = self.coordinator.reserve("work-a", mode="auto", now=0)
        self.coordinator.update("work-a", upload=IMAGE_B)
        self.coordinator.update("work-a", remove_image=True)
        self.assertFalse(self.coordinator.finish(first, result_key=IMAGE_A))
        self.assertEqual(self.coordinator.get("work-a").image_key, DEFAULT_IMAGE)

    def test_delete_during_capture_is_permanent(self):
        job = self.coordinator.reserve("work-a", mode="auto", now=0)
        self.coordinator.update("work-a", delete=True)
        self.assertFalse(self.coordinator.finish(job, result_key=IMAGE_A))
        self.assertTrue(self.coordinator.get("work-a").deleted)
        with self.assertRaisesRegex(CaptureRejected, "not_eligible"):
            self.coordinator.reserve("work-a", mode="auto", now=AUTO_SECONDS)

    def test_ongoing_capture_keeps_global_slot_even_after_revision_change(self):
        self.coordinator.create("work-b", "owner-b", "https://example.invalid/b")
        job = self.coordinator.reserve("work-a", mode="auto", now=0)
        self.coordinator.update("work-a", url="https://example.invalid/updated")
        with self.assertRaisesRegex(CaptureRejected, "concurrency_limit"):
            self.coordinator.reserve("work-b", mode="auto", now=0)
        self.assertFalse(self.coordinator.finish(job, result_key=None))
        job_b = self.coordinator.reserve("work-b", mode="auto", now=0)
        self.assertTrue(self.coordinator.finish(job_b, result_key=IMAGE_A))

    def test_bad_key_discards_result_and_frees_slot(self):
        job = self.coordinator.reserve("work-a", mode="auto", now=0)
        self.assertFalse(self.coordinator.finish(job, result_key="../unsafe.svg"))
        self.assertFalse(self.coordinator.has_active())
        with self.assertRaisesRegex(CaptureRejected, "unknown_or_finished_job"):
            self.coordinator.finish(job, result_key=IMAGE_A)

    def test_race_reserves_at_most_one_capture(self):
        self.coordinator.create("work-b", "owner-b", "https://example.invalid/b")
        def attempt(value):
            try:
                return self.coordinator.reserve(
                    "work-a" if value % 2 == 0 else "work-b", mode="auto", now=0)
            except CaptureRejected:
                return None
        with ThreadPoolExecutor(max_workers=16) as pool:
            jobs = [job for job in pool.map(attempt, range(32)) if job is not None]
        self.assertEqual(len(jobs), 1)
        self.assertFalse(self.coordinator.finish(jobs[0], result_key=None))

    def test_wrong_mode_invalid_time_and_invalid_update_fail_closed(self):
        with self.assertRaises(ValueError):
            self.coordinator.reserve("work-a", mode="manual", now=-1, actor_id="owner-a")
        with self.assertRaises(ValueError):
            self.coordinator.update("work-a", url="https://example.invalid/b",
                                    upload=IMAGE_A)
        with self.assertRaises(ValueError):
            self.coordinator.update("work-a", upload="not-hashed")
        self.assertEqual(self.coordinator.get("work-a").revision, 0)


if __name__ == "__main__":
    unittest.main()
