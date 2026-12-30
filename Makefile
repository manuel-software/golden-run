.PHONY: test e2e lint build release-version

test:
	python3 -m unittest discover -s tests

e2e:
	scripts/try-real-repos.sh

# https://docs.astral.sh/ruff/ https://docs.basedpyright.com/
lint:
	uvx ruff@0.17.8 check .
	uvx ruff@0.17.8 format --check .
	uvx basedpyright@1.40.3

build:
	uv build

release-version:
	sh scripts/check-release.sh
