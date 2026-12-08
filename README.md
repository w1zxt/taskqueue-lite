# taskqueue-lite

Лёгкая очередь фоновых задач на Python и SQLite: атомарное получение задач, повторные попытки с экспоненциальной задержкой и worker-процесс.

## Возможности
- SQLite без отдельного сервера; транзакционная блокировка при получении задачи.
- Статусы queued / running / failed / done.
- Повторные попытки и lease для восстановления после падения worker.
- CLI для добавления задач и просмотра очереди.
- Обработчик подключается как Python-функция module:function.

## Быстрый старт
Требуется Python 3.10+.

~~~bash
python taskqueue.py --db queue.db enqueue --name send_email --payload '{"to":"demo@example.com"}'
python taskqueue.py --db queue.db stats
python worker.py --db queue.db --handler handlers:process_task
~~~

Создай файл handlers.py с функцией process_task(payload: dict). Для однократного запуска worker добавь --once.

## Проверка
~~~bash
python -m unittest discover -s tests
~~~

## Безопасность
Не помещай пароли, токены и персональные данные в payload. Для production используй отдельного пользователя ОС, защищённый диск и резервное копирование SQLite.

---

# English

A small Python + SQLite background task queue with atomic reservation, exponential retry delays and a worker process.

## Features
- No external database server required.
- Atomic task reservation and expiring worker leases.
- queued / running / failed / done states.
- CLI to enqueue tasks and inspect queue statistics.
- Handlers are loaded as module:function.

## Quick start
Requires Python 3.10+.

~~~bash
python taskqueue.py --db queue.db enqueue --name send_email --payload '{"to":"demo@example.com"}'
python taskqueue.py --db queue.db stats
python worker.py --db queue.db --handler handlers:process_task
~~~

Create handlers.py with a process_task(payload: dict) function. Add --once for a single worker iteration.

## Tests
~~~bash
python -m unittest discover -s tests
~~~

Do not put credentials or sensitive personal data in task payloads.