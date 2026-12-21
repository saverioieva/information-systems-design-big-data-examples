.PHONY: up seed test notebook down
up:
	$(MAKE) -C ../shared spark-s3-up
seed:
	$(MAKE) -C ../shared seed-s3
test:
	$(MAKE) -C ../shared smoke-spark-s3
notebook:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=11-data-engineering-capstone.ipynb
down:
	$(MAKE) -C ../shared down

.PHONY: doctor status logs
doctor status logs:
	$(MAKE) -C ../shared $@
