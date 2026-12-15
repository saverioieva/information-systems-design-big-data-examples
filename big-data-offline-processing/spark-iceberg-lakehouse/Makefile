.PHONY: up seed test notebook down
up:
	$(MAKE) -C .. iceberg-up
seed:
	$(MAKE) -C .. seed-s3
test:
	$(MAKE) -C .. smoke-iceberg
notebook:
	$(MAKE) -C .. run-notebook NOTEBOOK=09-iceberg-lakehouse.ipynb
down:
	$(MAKE) -C .. down
