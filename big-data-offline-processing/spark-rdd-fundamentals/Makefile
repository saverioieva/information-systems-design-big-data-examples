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

.PHONY: doctor status logs
doctor status logs:
	$(MAKE) -C ../shared $@

BACKEND ?= hdfs
.PHONY: up-s3 up-both seed-s3 seed-both ftgo-revenue compare-storage notebook-ftgo notebook-storage
up-s3:
	$(MAKE) -C ../shared spark-s3-up
up-both: up
	$(MAKE) -C ../shared storage-up
seed-s3:
	$(MAKE) -C ../shared seed-s3
seed-both: seed
	$(MAKE) -C ../shared seed-s3
ftgo-revenue:
	$(MAKE) -C ../shared rdd-analytics BACKEND=$(BACKEND)
compare-storage:
	$(MAKE) -C ../shared rdd-analytics BACKEND=both
notebook-ftgo:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=14-spark-rdd-ftgo.ipynb
notebook-storage:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=15-spark-rdd-storage.ipynb
