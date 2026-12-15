.PHONY: up up-s3 seed seed-s3 test test-s3 notebook down
up:
	$(MAKE) -C .. spark-hdfs-up
up-s3:
	$(MAKE) -C .. spark-s3-up
seed:
	$(MAKE) -C .. seed-hdfs
seed-s3:
	$(MAKE) -C .. seed-s3
test:
	$(MAKE) -C .. smoke-spark-hdfs
test-s3:
	$(MAKE) -C .. smoke-spark-s3
notebook:
	$(MAKE) -C .. run-notebook NOTEBOOK=05-spark-dataframes.ipynb
down:
	$(MAKE) -C .. down
