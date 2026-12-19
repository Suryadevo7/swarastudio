.PHONY: setup models dev serve test test-slow e2e lint fmt test-audio

setup:            ## one-time install (Python envs, npm, test audio)
	./scripts/setup.sh

models:           ## download separation models + fonts (~1.3 GB, once)
	cd backend && ../scripts/uvrun python ../scripts/download_models.py

dev:              ## API + worker + Vite dev server (phone: http://<laptop-ip>:5173)
	./scripts/dev.sh

serve:            ## build the frontend and serve everything on :8000 (best for phones)
	cd frontend && npm run build
	SERVE=1 ./scripts/dev.sh

test:             ## fast tests (ML mocked) + frontend checks
	cd backend && ../scripts/uvrun pytest
	cd frontend && npm run typecheck && npm run lint && npm test

test-slow:        ## real-model tests (slow, needs models)
	cd backend && SWARA_FAKE_MODELS=0 ../scripts/uvrun pytest -m slow -p no:cacheprovider

e2e:              ## Playwright smoke test (starts its own servers in fake-model mode)
	cd frontend && npx playwright test --trace off

lint:
	cd backend && ../scripts/uvrun ruff check app tests ../scripts && ../scripts/uvrun mypy app
	cd frontend && npm run typecheck && npm run lint

fmt:
	cd backend && ../scripts/uvrun ruff check --fix app tests ../scripts && ../scripts/uvrun ruff format app tests ../scripts

test-audio:
	cd backend && ../scripts/uvrun python ../scripts/make_test_audio.py
