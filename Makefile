.PHONY: dev-up dev-down migrate test seed shell logs

dev-up:
	python scripts/init_dev.py
	docker compose build backend nginx
	docker compose up -d

dev-down:
	docker compose down

migrate:
	docker compose run --rm backend python manage.py migrate

test:
	docker compose run --rm -e DJANGO_SETTINGS_MODULE=config.settings.test backend python -m pytest

seed:
	docker compose run --rm backend python manage.py seed_demo

shell:
	docker compose run --rm backend python manage.py shell

logs:
	docker compose logs -f backend worker worker-ml worker-data ai-service
