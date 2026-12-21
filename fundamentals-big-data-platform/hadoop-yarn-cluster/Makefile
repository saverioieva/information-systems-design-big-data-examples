.PHONY: up seed wordcount pi status blocks fail recover test down notebook
up:
	$(MAKE) -C .. hadoop-up
seed:
	$(MAKE) -C .. seed-hdfs
wordcount:
	$(MAKE) -C .. wordcount
pi:
	$(MAKE) -C .. pi
status:
	$(MAKE) -C .. yarn-status
blocks:
	$(MAKE) -C .. blocks
fail:
	$(MAKE) -C .. worker-failure
recover:
	$(MAKE) -C .. recover
test:
	$(MAKE) -C .. smoke-hadoop
down:
	$(MAKE) -C .. hadoop-down
notebook:
	$(MAKE) -C .. notebook

.PHONY: demo
demo:
	$(MAKE) up
	$(MAKE) seed
	$(MAKE) wordcount
	$(MAKE) ftgo-revenue
	$(MAKE) pi
	$(MAKE) status
	$(MAKE) blocks

# Start storage independently; `up` / `yarn-up` enable distributed compute.
.PHONY: hdfs-up hdfs-prepare hdfs-inspect hdfs-report hdfs-replicate hdfs-verify hdfs-fail hdfs-recover hdfs-cleanup hdfs-demo hdfs-down yarn-up
hdfs-up hdfs-prepare hdfs-inspect hdfs-report hdfs-replicate hdfs-verify hdfs-fail hdfs-recover hdfs-cleanup hdfs-demo:
	$(MAKE) -C .. $@
hdfs-down:
	$(MAKE) -C .. hadoop-down
yarn-up: up

.PHONY: doctor logs
doctor logs:
	$(MAKE) -C .. $@

.PHONY: ftgo-revenue ftgo-verify
ftgo-revenue ftgo-verify:
	$(MAKE) -C .. $@
