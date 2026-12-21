.PHONY: up up-s3 seed seed-s3 test test-s3 notebook down
up:
	$(MAKE) -C ../shared spark-hdfs-up
up-s3:
	$(MAKE) -C ../shared spark-s3-up
seed:
	$(MAKE) -C ../shared seed-hdfs
seed-s3:
	$(MAKE) -C ../shared seed-s3
test:
	$(MAKE) -C ../shared smoke-spark-hdfs
test-s3:
	$(MAKE) -C ../shared smoke-spark-s3
notebook:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=05-spark-dataframes.ipynb
down:
	$(MAKE) -C ../shared down

.PHONY: doctor status logs
doctor status logs:
	$(MAKE) -C ../shared $@
