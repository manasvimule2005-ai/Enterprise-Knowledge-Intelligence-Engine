.PHONY: help install test eval lint format run up down clean

PYTHON ?= python

help:
	@echo "Enterprise Knowledge Intelligence Engine - Make commands:"
	@echo "  make install    - Install backend dependencies"
	@echo "  make test       - Run backend unit and integration tests (pytest)"
	@echo "  make eval       - Run 55-question evaluation ablation & security leakage harness"
	@echo "  make lint       - Run ruff linter"
	@echo "  make format     - Run code formatting"
	@echo "  make run        - Run backend API server locally"
	@echo "  make up         - Start full stack with Docker Compose"
	@echo "  make down       - Stop Docker Compose services"
	@echo "  make clean      - Remove temp files, caches, and test artifacts"

install:
	cd backend && pip install -r requirements.txt -r requirements-test.txt

test:
	cd backend && pytest tests/ -v

eval:
	cd backend && $(PYTHON) ../eval/generate_corpus.py
	cd backend && $(PYTHON) ../eval/run_eval.py

lint:
	ruff check backend/ app/

format:
	ruff format backend/ app/

run:
	cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

up:
	docker compose up -d --build

down:
	docker compose down

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	rm -rf backend/uploads/* backend/eke.db
