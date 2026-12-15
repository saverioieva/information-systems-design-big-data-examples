.PHONY: up seed setup formats test notebook down
up:
	$(MAKE) -C .. hive-up
seed:
	$(MAKE) -C .. seed-hdfs
setup:
	$(MAKE) -C .. hive-setup
formats:
	$(MAKE) -C .. hive-formats
test:
	$(MAKE) -C .. smoke-hive
notebook:
	$(MAKE) -C .. run-notebook NOTEBOOK=01-hive-fundamentals.ipynb
down:
	$(MAKE) -C .. hive-down

.PHONY: up-shared test-shared notebook-shared
up-shared:
	$(MAKE) -C .. hive-spark-up
test-shared:
	$(MAKE) -C .. smoke-hive-spark
notebook-shared:
	$(MAKE) -C .. run-notebook NOTEBOOK=11-hive-spark-interoperability.ipynb
