.PHONY: up seed setup formats test notebook down
up:
	$(MAKE) -C ../shared hive-up
seed:
	$(MAKE) -C ../shared seed-hdfs
setup:
	$(MAKE) -C ../shared hive-setup
formats:
	$(MAKE) -C ../shared hive-formats
test:
	$(MAKE) -C ../shared smoke-hive
notebook:
	$(MAKE) -C ../shared run-notebook NOTEBOOK=01-hive-fundamentals.ipynb
down:
	$(MAKE) -C ../shared hive-down


.PHONY: doctor status logs
doctor status logs:
	$(MAKE) -C ../shared $@
