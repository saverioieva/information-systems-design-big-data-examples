.PHONY: up seed test notebook notebook-execution down
up:
	$(MAKE) -C .. spark-hdfs-up
seed:
	$(MAKE) -C .. seed-hdfs
test:
	$(MAKE) -C .. smoke-spark-hdfs
notebook:
	$(MAKE) -C .. run-notebook NOTEBOOK=03-spark-rdd.ipynb
notebook-execution:
	$(MAKE) -C .. run-notebook NOTEBOOK=04-spark-execution.ipynb
down:
	$(MAKE) -C .. down
