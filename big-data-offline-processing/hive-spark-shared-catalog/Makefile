.PHONY: up seed test notebook down
up:
	$(MAKE) -C ../shared hive-spark-up
seed:
	$(MAKE) -C ../shared seed-hdfs
test:
	$(MAKE) -C ../shared smoke-hive-spark
notebook:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=09-hive-spark-interoperability.ipynb
down:
	$(MAKE) -C ../shared down

.PHONY: doctor status logs
doctor status logs:
	$(MAKE) -C ../shared $@
