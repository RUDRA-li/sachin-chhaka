
import random
import threading
import time
from collections import deque
from datetime import datetime


class MessageQueue:
    def __init__(self):
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.worker = None

        self.jobs = deque()
        self.logs = []
        self.running = False
        self.mode = "sequential"

    def log(self, message, status="info"):
        entry = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "status": status,
            "message": message
        }

        with self.lock:
            self.logs.append(entry)
            self.logs = self.logs[-500:]

    def prepare(
        self,
        thread_ids,
        messages,
        mode="sequential",
        repeat_count=1
    ):
        thread_ids = [
            str(x).strip() for x in thread_ids
            if str(x).strip()
        ]

        messages = [
            str(x).strip() for x in messages
            if str(x).strip()
        ]

        if not thread_ids:
            raise ValueError("At least one group ID is required.")

        if not messages:
            raise ValueError("At least one message is required.")

        if mode not in ("sequential", "random", "repeat"):
            raise ValueError("Invalid message mode.")

        if not 1 <= int(repeat_count) <= 100:
            raise ValueError("Repeat count must be between 1 and 100.")

        if mode == "random":
            random.shuffle(messages)

        jobs = []

        for group_index, thread_id in enumerate(thread_ids):
            for repeat_index in range(int(repeat_count)):
                if mode == "random":
                    message = random.choice(messages)
                else:
                    message = messages[
                        (group_index + repeat_index) % len(messages)
                    ]

                jobs.append({
                    "id": len(jobs) + 1,
                    "thread_id": thread_id,
                    "message": message,
                    "status": "prepared"
                })

        with self.lock:
            if self.running:
                raise RuntimeError("Stop the current queue first.")

            self.jobs = deque(jobs)
            self.logs = []
            self.mode = mode

        self.log(f"Prepared {len(jobs)} message jobs.", "success")

        return jobs

    def start(self, min_delay=15, max_delay=30):
        min_delay = float(min_delay)
        max_delay = float(max_delay)

        if min_delay < 1 or max_delay < min_delay:
            raise ValueError("Invalid delay range.")

        with self.lock:
            if self.running:
                raise RuntimeError("Queue is already running.")

            if not self.jobs:
                raise RuntimeError("Prepare the queue first.")

            self.stop_event.clear()
            self.running = True

            self.worker = threading.Thread(
                target=self._run,
                args=(min_delay, max_delay),
                daemon=True
            )
            self.worker.start()

        self.log("Queue started.", "success")

    def _run(self, min_delay, max_delay):
        try:
            while not self.stop_event.is_set():
                with self.lock:
                    if not self.jobs:
                        break

                    job = self.jobs.popleft()

                # This queue prepares messages for manual sending.
                # It does not connect to Instagram or send messages.
                job["status"] = "ready_for_manual_sending"

                self.log(
                    f"Group {job['thread_id']}: message ready for manual sending.",
                    "ready"
                )

                if self.stop_event.wait(
                    random.uniform(min_delay, max_delay)
                ):
                    break

        except Exception as error:
            self.log(f"Queue error: {error}", "error")

        finally:
            with self.lock:
                self.running = False

            self.log("Queue stopped.", "info")

    def stop(self):
        self.stop_event.set()
        self.log("Stop requested.", "warning")

    def status(self):
        with self.lock:
            return {
                "running": self.running,
                "mode": self.mode,
                "remaining": len(self.jobs),
                "queue": list(self.jobs),
                "logs": list(self.logs)
            }


message_queue = MessageQueue()
