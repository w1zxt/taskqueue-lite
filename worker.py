"""Run a queue worker with a handler exposed as module:function."""
import argparse
import importlib
import time

from taskqueue import TaskQueue


def load_handler(spec: str):
    module_name, separator, function_name = spec.partition(":")
    if not separator:
        raise ValueError("Handler must use module:function syntax")
    module = importlib.import_module(module_name)
    handler = getattr(module, function_name)
    if not callable(handler):
        raise TypeError("Configured handler is not callable")
    return handler


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="queue.db")
    parser.add_argument("--handler", required=True, help="Python handler as module:function")
    parser.add_argument("--poll", type=float, default=1.0)
    parser.add_argument("--lease", type=int, default=60)
    parser.add_argument("--once", action="store_true", help="Process at most one task")
    args = parser.parse_args()
    handler = load_handler(args.handler)
    queue = TaskQueue(args.db)

    while True:
        task = queue.reserve(lease_seconds=args.lease)
        if task is None:
            if args.once:
                return
            time.sleep(max(0.1, args.poll))
            continue
        try:
            handler(task["payload"])
            queue.ack(task["id"])
            print(f"completed {task['id']}")
        except Exception as exc:  # handler failures are recorded for retry
            will_retry = queue.fail(task["id"], f"{type(exc).__name__}: {exc}")
            print(f"failed {task['id']}; retry={will_retry}")
        if args.once:
            return


if __name__ == "__main__":
    main()
