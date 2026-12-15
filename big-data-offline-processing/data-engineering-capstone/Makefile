.PHONY: up seed test notebook down
up:
	$(MAKE) -C .. spark-s3-up
seed:
	$(MAKE) -C .. seed-s3
test:
	$(MAKE) -C .. smoke-spark-s3
notebook:
	$(MAKE) -C .. run-notebook NOTEBOOK=10-data-engineering-capstone.ipynb
down:
	$(MAKE) -C .. down
