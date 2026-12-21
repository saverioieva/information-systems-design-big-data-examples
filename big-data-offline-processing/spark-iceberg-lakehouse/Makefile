.PHONY: up seed test notebook down
up:
	$(MAKE) -C ../shared iceberg-up
seed:
	$(MAKE) -C ../shared seed-s3
test:
	$(MAKE) -C ../shared smoke-iceberg
notebook:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=10-iceberg-lakehouse.ipynb
down:
	$(MAKE) -C ../shared down

.PHONY: doctor status logs
doctor status logs:
	$(MAKE) -C ../shared $@
