COMPOSE = docker compose
COUNT ?= 12
WORKERS ?= 4
MAPPERS ?= 2
REDUCERS ?= 2
DOCUMENTS ?= 256
WORDS ?= 50000
SEED ?= 42
REPEATS ?= 3
WORKER_COUNTS ?= 1,2,4,8
MODE ?= sample
DATASET_ID ?=
JOB_ID ?=
TOOLS = $(COMPOSE) run --rm -T tools python -m app.demo

.PHONY: up seed run-job job-status resume scale-mappers scale-reducers demo-worker-failure demo-data-skew groups demo benchmark status logs down reset test
up:
	$(COMPOSE) up -d --build --remove-orphans --scale mapper=$(MAPPERS) --scale reducer=$(REDUCERS) --wait
	$(COMPOSE) build tools
	$(TOOLS) ready --mappers $(MAPPERS) --reducers $(REDUCERS)
seed:
	$(TOOLS) seed --count $(COUNT) --words $(WORDS) --seed $(SEED) --mode $(MODE)
run-job:
	$(TOOLS) run --count $(COUNT) --words $(WORDS) --seed $(SEED) --mode $(MODE) $(if $(DATASET_ID),--dataset $(DATASET_ID))
job-status:
	$(TOOLS) status $(if $(JOB_ID),--job $(JOB_ID))
resume:
	$(TOOLS) wait $(if $(JOB_ID),--job $(JOB_ID))
scale-mappers:
	$(COMPOSE) up -d --no-deps --scale mapper=$(WORKERS) mapper
scale-reducers:
	$(COMPOSE) up -d --no-deps --scale reducer=$(WORKERS) reducer
demo-worker-failure:
	$(TOOLS) fault --count 40
demo-data-skew:
	$(TOOLS) skew --count $(COUNT)
groups:
	$(COMPOSE) exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:19092 --describe --group mapreduce-mappers
	$(COMPOSE) exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:19092 --describe --group mapreduce-reducers
demo:
	$(MAKE) up MAPPERS=2 REDUCERS=2
	$(TOOLS) run --count 12
benchmark:
	$(MAKE) up MAPPERS=1 REDUCERS=1
	@set -eu; \
	counts=$$(printf '%s' '$(WORKER_COUNTS)' | tr ',' ' '); \
	case " $$counts " in ' 1 '*) ;; *) echo 'WORKER_COUNTS must start with 1'; exit 1;; esac; \
	for n in $$counts; do case $$n in 1|2|3|4|5|6|7|8) ;; *) echo 'Use worker counts 1 through 8'; exit 1;; esac; done; \
	tmp=$$(mktemp); trap 'rm -f "$$tmp" "$$tmp.row"' EXIT HUP INT TERM; \
	echo 'Generating one reusable dataset: $(DOCUMENTS) x $(WORDS) words (seed=$(SEED))'; \
	did=$$($(TOOLS) prepare --count $(DOCUMENTS) --words $(WORDS) --seed $(SEED) --mode synthetic); \
	for n in $$counts; do \
	  $(COMPOSE) up -d --no-deps --scale mapper=$$n --scale reducer=$$n mapper reducer; \
	  $(TOOLS) benchmark --dataset "$$did" --workers $$n --repeats $(REPEATS) > "$$tmp.row"; \
	  test -s "$$tmp.row"; cat "$$tmp.row" >> "$$tmp"; rm -f "$$tmp.row"; \
	done; \
	echo 'Median seconds; N mapper + N reducer containers, 8 logical partitions per topic'; \
	awk 'BEGIN {printf "%7s %10s %10s %10s %9s %11s %11s %11s\n", "N", "Map+send", "Tail", "Total", "Speedup", "Efficiency", "Map used", "Reduce used"} NR==1 {base=$$4} {printf "%7d %10.4f %10.4f %10.4f %8.2fx %10.1f%% %11.1f %11.1f\n", $$1,$$2,$$3,$$4,base/$$4,100*base/$$4/$$1,$$5,$$6}' "$$tmp"
status:
	$(COMPOSE) ps
logs:
	$(COMPOSE) logs --tail=100
down:
	$(COMPOSE) down --remove-orphans
reset:
	$(COMPOSE) down -v --remove-orphans
test:
	$(COMPOSE) run --rm --build --no-deps tools python -m unittest discover -s tests -v
