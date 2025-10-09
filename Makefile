## TODO: UPDATE ME!!!!

.PHONY: help install generate-data run dev realtime docker-build docker-up docker-down clean

help:
	@echo "Available commands:"
	@echo "  make install        - Install dependencies"
	@echo "  make generate-data  - Generate sample data files"
	@echo "  make run           - Run the FastAPI application"
	@echo "  make dev           - Run in development mode with auto-reload"
	@echo "  make realtime      - Start real-time transaction generator"
	@echo "  make docker-build  - Build Docker image"
	@echo "  make docker-up     - Start Docker containers"
	@echo "  make docker-down   - Stop Docker containers"
	@echo "  make clean         - Clean generated data and cache"

install:
	pip3 install -r src/requirements.txt

generate-data:
	python3 data/generate_all.py

run:
	uvicorn main:app --host 0.0.0.0 --port 8000

dev:
	uvicorn main:app --host 0.0.0.0 --port 8000 --reload

realtime:
	python3 playground/realtime_generator.py

docker-build:
	docker-compose build

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

clean:
	rm -rf data/samples/*.json
	rm -rf __pycache__
	rm -rf data/__pycache__
	rm -rf data/generators/__pycache__
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

