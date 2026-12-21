.PHONY: up seed setup test notebook down
up:
	$(MAKE) -C ../shared hive-s3-up
seed:
	$(MAKE) -C ../shared hive-s3-seed
setup:
	$(MAKE) -C ../shared hive-s3-setup
test:
	$(MAKE) -C ../shared smoke-hive-s3
notebook:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=12-hive-s3-fundamentals.ipynb
	$(MAKE) -C ../shared run-notebook NOTEBOOK=13-hive-hdfs-vs-s3.ipynb
down:
	$(MAKE) -C ../shared down

.PHONY: doctor status logs
doctor status logs:
	$(MAKE) -C ../shared $@
