.PHONY: up seed test notebook notebook-execution down
up:
	$(MAKE) -C ../shared spark-hdfs-up
seed:
	$(MAKE) -C ../shared seed-hdfs
test:
	$(MAKE) -C ../shared smoke-spark-hdfs
notebook:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=03-spark-rdd.ipynb
notebook-execution:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=04-spark-execution.ipynb
down:
	$(MAKE) -C ../shared down
