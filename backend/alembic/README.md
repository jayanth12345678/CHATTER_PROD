# Migrations

One initial revision creates the whole schema. After that, every schema change
gets its own revision generated with:

```bash
../venv/Scripts/python -m alembic revision --autogenerate -m "describe change"
../venv/Scripts/python -m alembic upgrade head
```

Production runs `alembic upgrade head` before the API starts (see `Dockerfile`).
