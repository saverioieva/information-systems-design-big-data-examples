# Convenience targets. Each lab also has its own Makefile.
.PHONY: demo-mapreduce demo-distributed demo-storage demo-stream stop-mapreduce stop-distributed stop-storage stop-stream test

demo-mapreduce:
	$(MAKE) -C mapreduce-fundamentals demo

demo-distributed:
	$(MAKE) -C distributed-mapreduce demo

demo-storage:
	$(MAKE) -C data-storage-patterns demo

demo-stream:
	$(MAKE) -C stream-processing-fundamentals demo

stop-mapreduce:
	$(MAKE) -C mapreduce-fundamentals down

stop-distributed:
	$(MAKE) -C distributed-mapreduce down

stop-storage:
	$(MAKE) -C data-storage-patterns down

stop-stream:
	$(MAKE) -C stream-processing-fundamentals down

test:
	$(MAKE) -C mapreduce-fundamentals test
	$(MAKE) -C distributed-mapreduce test
	$(MAKE) -C data-storage-patterns test
	$(MAKE) -C stream-processing-fundamentals test
