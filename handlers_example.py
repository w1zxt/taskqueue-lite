"""Example task handler. Copy and adapt this file as handlers.py."""


def process_task(payload: dict) -> None:
    task_name = payload.get("task", "demo")
    print(f"Processing task: {task_name}")
