.PHONY: dev-up dev-down migrate test seed shell logs

dev-up:
	docker compose up -d --build

dev-down:
	docker compose down

migrate:
	docker compose run --rm backend python manage.py migrate

test:
	docker compose run --rm backend pytest -q

seed:
	docker compose run --rm backend python manage.py seed_demo

shell:
	docker compose run --rm backend python manage.py shell

logs:
	docker compose logs -f backend worker
