# lms-backend

FastAPI backend of the LMS. See the repository README and `make help`.

```sh
uv sync                                              # from the repository root
cd backend
uv run alembic upgrade head                          # apply migrations
uv run uvicorn app.main:create_app --factory --reload
uv run pytest
```
