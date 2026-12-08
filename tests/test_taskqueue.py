import tempfile
import unittest
from pathlib import Path

from taskqueue import TaskQueue


class TaskQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.queue = TaskQueue(str(Path(self.temp.name) / "test.db"))

    def tearDown(self):
        self.temp.cleanup()

    def test_enqueue_reserve_and_ack(self):
        task_id = self.queue.enqueue("send_email", {"to": "demo@example.com"})
        task = self.queue.reserve()
        self.assertEqual(task["id"], task_id)
        self.assertEqual(task["payload"]["to"], "demo@example.com")
        self.assertTrue(self.queue.ack(task_id))
        self.assertEqual(self.queue.stats()["done"], 1)

    def test_failed_task_retries_then_stops(self):
        task_id = self.queue.enqueue("unstable", {}, max_attempts=2)
        first = self.queue.reserve()
        self.assertEqual(first["attempts"], 1)
        self.assertTrue(self.queue.fail(task_id, "temporary", base_delay=0))
        second = self.queue.reserve()
        self.assertEqual(second["attempts"], 2)
        self.assertFalse(self.queue.fail(task_id, "permanent", base_delay=0))
        self.assertEqual(self.queue.stats()["failed"], 1)

    def test_empty_queue(self):
        self.assertIsNone(self.queue.reserve())


if __name__ == "__main__":
    unittest.main()
