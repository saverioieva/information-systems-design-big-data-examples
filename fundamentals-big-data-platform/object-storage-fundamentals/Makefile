.PHONY: up seed inspect test notebook down
up:
	$(MAKE) -C .. storage-up
seed:
	$(MAKE) -C .. seed-s3
inspect:
	$(MAKE) -C .. inspect-storage
test:
	$(MAKE) -C .. smoke-s3
notebook:
	$(MAKE) -C .. run-notebook NOTEBOOK=01-object-storage.ipynb
down:
	$(MAKE) -C .. down

.PHONY: demo
demo:
	$(MAKE) up
	$(MAKE) seed
	$(MAKE) test
	$(MAKE) inspect

.PHONY: doctor status logs
doctor status logs:
	$(MAKE) -C .. $@
