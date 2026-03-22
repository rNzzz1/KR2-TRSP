# KR-2 FastAPI App

FastAPI application for tasks 3.1-3.2 and 5.1-5.5.

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

## Demo credentials

- `username`: `user123`
- `password`: `password123`

## Main endpoints

- `POST /create_user`
- `GET /product/{product_id}`
- `GET /products/search`
- `POST /login`
- `GET /user`
- `GET /profile`
- `GET /headers`
- `GET /info`
