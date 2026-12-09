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
	$(MAKE) pi
	$(MAKE) status
	$(MAKE) blocks
