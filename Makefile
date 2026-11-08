.DEFAULT_GOAL := help
.PHONY: help up down build rebuild logs ps restart health web web-deploy migrate migration migrate-down migrate-remote backup db-shell redis-shell backend-shell metrics test backend-test mobile-test mobile-typecheck backend-install backend-run mobile-install mobile-start mobile-start-clear mobile-ios mobile-android mobile-web build-configure build-ios build-android build-ios-store build-android-store build-all update qa-bots qa-replay


up: ## Start db, redis and backend (builds the backend image)
	docker compose up -d --build

down: ## Stop everything, keep the data volumes
	docker compose down

build: ## Rebuild the backend image
	docker compose build backend

rebuild: ## Rebuild the backend image from scratch, no cache
	docker compose build --no-cache backend

logs: ## Follow the backend log
	docker compose logs -f backend

ps: ## Show container status
	docker compose ps

restart: ## Restart the backend only
	docker compose restart backend

health: ## Ask the backend whether it, the db and redis are alive
	curl -s localhost:8000/health

web: ## Export the web client into backend/web on the host (debugging the export only)
	cd mobile && npx expo export --platform web --output-dir ../backend/web

web-deploy: ## Rebuild and restart the backend; the image builds the web client itself
	docker compose up -d --build backend


migrate: ## Apply all pending migrations
	docker compose run --rm backend alembic upgrade head

migration: ## Autogenerate a migration: make migration name="add x"
	docker compose run --rm backend alembic revision --autogenerate -m "$(name)"

migrate-down: ## Roll back the last migration
	docker compose run --rm backend alembic downgrade -1

migrate-remote: ## Migrate a managed database from the host: DATABASE_URL=... make migrate-remote
	@test -n "$(DATABASE_URL)" || { echo "set DATABASE_URL to the managed database"; exit 1; }
	cd backend && uv run alembic upgrade head
	@# Nothing configures alembic logging, so `upgrade` is silent whether it moved
	@# the database or found nothing to do. Print where we ended up.
	@cd backend && printf 'now at: ' && uv run alembic current

qa-bots: ## AI testers: 55 live conversations for one language, judged: make qa-bots lang=fr [args="--budget 10"]
	@test -n "$(lang)" || { echo "set lang, e.g. make qa-bots lang=fr"; exit 1; }
	cd backend && uv run python -m qa.run bots --lang $(lang) $(args)

qa-replay: ## AI testers: re-translate and re-judge the regression set for one language: make qa-replay lang=fr
	@test -n "$(lang)" || { echo "set lang, e.g. make qa-replay lang=fr"; exit 1; }
	cd backend && uv run python -m qa.run replay --lang $(lang) $(args)

purge-remote: ## Show the user data a managed DB holds: DATABASE_URL=... make purge-remote. YES=1 deletes it
	@test -n "$(DATABASE_URL)" || { echo "set DATABASE_URL to the managed database"; exit 1; }
	@cd backend && uv run python ../scripts/purge-data.py $(if $(YES),--yes,)

backup: ## Dump the database to ~/verba-backups and prune old dumps
	./scripts/backup-db.sh

db-shell: ## psql inside the db container
	docker compose exec db psql -U verba_dev -d verba

redis-shell: ## redis-cli inside the redis container
	docker compose exec redis redis-cli

backend-shell: ## bash inside the backend container
	docker compose exec backend bash


metrics: ## Follow the translation latency/cost summary lines
	docker compose logs -f backend | grep translation_summary


test: backend-test mobile-test ## Run both suites
	@echo "backend + mobile suites passed"

backend-test: ## pytest
	cd backend && uv run pytest

mobile-test: ## jest
	cd mobile && npx jest

mobile-typecheck: ## tsc --noEmit
	cd mobile && npx tsc --noEmit


backend-install: ## Sync the backend virtualenv from uv.lock
	cd backend && uv sync

backend-run: ## Run the backend on the host with reload (needs db+redis up)
	cd backend && uv run uvicorn app.main:app --reload

mobile-install: ## npm install
	cd mobile && npm install

mobile-start: ## Start the Expo dev server
	cd mobile && npm start

mobile-start-clear: ## Start Expo with a cleared cache
	cd mobile && npx expo start --clear

mobile-ios: ## Open the app in the iOS simulator
	cd mobile && npm run ios

mobile-android: ## Open the app on Android
	cd mobile && npm run android

mobile-web: ## Open the app in a browser via the Expo dev server
	cd mobile && npm run web


build-configure: ## One-time EAS build setup
	cd mobile && npx eas-cli build:configure

build-ios: ## EAS build for iOS — installable APK-equivalent for testing
	cd mobile && npx eas-cli build --platform ios --profile preview

build-android: ## EAS build for Android — installable APK for testing
	cd mobile && npx eas-cli build --platform android --profile preview

build-ios-store: ## EAS build for iOS — for the App Store
	cd mobile && npx eas-cli build --platform ios --profile production

build-android-store: ## EAS build for Android — AAB for Google Play
	cd mobile && npx eas-cli build --platform android --profile production

build-all: ## EAS build for both platforms
	cd mobile && npx eas-cli build --platform all

update: ## Send a JS-only fix to installed preview builds: make update m="what changed"
	@test -n "$(m)" || { echo 'say what changed: make update m="..."'; exit 1; }
	@# eas update bundles on this machine and never reads the build env in eas.json.
	@# Without the URL the bundle falls back to localhost, and a release build refuses to start.
	cd mobile && EXPO_PUBLIC_API_URL=$$(node -p "require('./eas.json').build.preview.env.EXPO_PUBLIC_API_URL") \
		SENTRY_DISABLE_AUTO_UPLOAD=true npx eas-cli@latest update --channel preview -m "$(m)"

help: ## Show this list
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
