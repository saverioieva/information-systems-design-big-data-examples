.PHONY: up seed compute-up run-job compute-down inspect test down
up:
	$(MAKE) -C .. storage-up
seed:
	$(MAKE) -C .. seed-s3
compute-up:
	$(MAKE) -C .. compute-up
run-job:
	$(MAKE) -C .. run-job
compute-down:
	$(MAKE) -C .. compute-down
inspect:
	$(MAKE) -C .. inspect-storage
test:
	$(MAKE) -C .. run-job
down:
	$(MAKE) -C .. down

.PHONY: demo
demo:
	$(MAKE) up
	$(MAKE) seed
	$(MAKE) compute-up
	$(MAKE) run-job
	$(MAKE) compute-down
	$(MAKE) inspect
