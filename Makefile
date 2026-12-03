PY ?= python
export PYTHONPATH := src

install:
	$(PY) -m pip install -r requirements.txt

run:            ## real UCI data (downloads ~44 MB on first run)
	$(PY) -m revforecast.pipeline

demo:           ## synthetic data, no download
	$(PY) -m revforecast.pipeline --demo

slides:         ## LinkedIn carousel from outputs/dashboard.json
	$(PY) -m revforecast.slides

test:
	$(PY) -m pytest -q

api:
	uvicorn revforecast.api:app --reload

site:           ## open http://localhost:8080 after `make run`
	cd site && $(PY) -m http.server 8080

docker:
	docker build -t retail-revenue-forecast .
	docker run -p 8000:8000 -v $(PWD)/outputs:/app/outputs retail-revenue-forecast

.PHONY: install run demo slides test api site docker
