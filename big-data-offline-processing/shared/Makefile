COMPOSE = docker compose --profile hadoop --profile s3 --profile spark --profile notebook --profile hive --profile iceberg
HADOOP = $(COMPOSE) exec -T namenode
HDFS = $(HADOOP) /opt/hadoop/bin/hdfs
PY = $(COMPOSE) exec -T jupyter python
COUNT ?= 20000
WORKERS ?= 2
MAPPERS ?= 4
POINTS ?= 10000
NOTEBOOK ?= 01-hive-fundamentals.ipynb
.PHONY: notebook hadoop-up hadoop-down storage-up compute-up compute-down seed seed-hdfs seed-s3 wordcount pi yarn-status blocks logs job-logs worker-failure recover test smoke-hadoop smoke-s3 run-job inspect-storage run-notebook down reset status
notebook:
	$(COMPOSE) up -d --build --wait jupyter
hadoop-up:
	$(COMPOSE) build datanode1
	ENABLE_YARN=true $(COMPOSE) up -d --wait --wait-timeout 240 namenode resourcemanager
	ENABLE_YARN=true $(COMPOSE) up -d --no-build datanode1 datanode2 datanode3 hdfs-browser
	$(COMPOSE) exec -T datanode1 java -version
	$(HADOOP) timeout 300 bash -ec 'for i in $$(seq 1 90); do timeout 10 /opt/hadoop/bin/hdfs dfsadmin -report | grep -q "Live datanodes (3)" && exit 0; sleep 2; done; exit 1'
	$(HADOOP) timeout 180 /opt/hadoop/bin/hdfs dfsadmin -safemode wait
	$(HADOOP) timeout 240 bash -s < scripts/wait_yarn.sh
	$(HDFS) dfs -mkdir -p /tmp /user/hive /warehouse /mr-history/tmp /mr-history/done
	$(HDFS) dfs -chmod 1777 /tmp
	$(COMPOSE) up -d --wait --wait-timeout 240 historyserver
hadoop-down:
	$(COMPOSE) stop hdfs-browser historyserver resourcemanager datanode1 datanode2 datanode3 namenode
storage-up:
	$(COMPOSE) up -d seaweedfs
	$(MAKE) notebook
	$(PY) -m scripts.s3_tools wait
compute-up:
	$(MAKE) notebook
	$(COMPOSE) up -d --no-build --scale spark-worker=$(WORKERS) spark-master spark-worker
	$(PY) -m scripts.wait_spark $(WORKERS)
compute-down:
	$(COMPOSE) stop spark-worker spark-master
	$(COMPOSE) rm -f spark-worker spark-master
seed: notebook
	$(PY) -m scripts.generate --count $(COUNT)
seed-hdfs: seed
	$(HDFS) dfs -mkdir -p /data/ftgo/orders /data/ftgo/documents /data/ftgo/logs /data/ftgo/restaurants
	$(HADOOP) bash -ec '/opt/hadoop/bin/hdfs dfs -put -f /datasets/orders/part-*.csv /data/ftgo/orders/'
	$(HDFS) dfs -put -f /datasets/documents.txt /data/ftgo/documents/
	$(HDFS) dfs -put -f /datasets/events.log /data/ftgo/logs/
	$(HDFS) dfs -put -f /datasets/restaurants.csv /data/ftgo/restaurants/
	$(HDFS) dfs -put -f /datasets/manifest.json /data/ftgo/
seed-s3: seed
	$(PY) -m scripts.s3_tools seed
wordcount:
	$(HADOOP) bash -ec '/opt/hadoop/bin/hdfs dfs -rm -r -f /lab/offline-wordcount; /opt/hadoop/bin/yarn jar /opt/hadoop/share/hadoop/mapreduce/hadoop-mapreduce-examples-3.5.0.jar wordcount /data/ftgo/documents /lab/offline-wordcount'
	$(HDFS) dfs -cat /lab/offline-wordcount/part-r-00000
pi:
	$(HADOOP) /opt/hadoop/bin/yarn jar /opt/hadoop/share/hadoop/mapreduce/hadoop-mapreduce-examples-3.5.0.jar pi $(MAPPERS) $(POINTS)
yarn-status:
	$(HADOOP) /opt/hadoop/bin/yarn node -list -all
	$(HADOOP) /opt/hadoop/bin/yarn application -list -appStates ALL
blocks:
	$(HDFS) fsck /data/ftgo/orders -files -blocks -locations
job-logs:
	$(HADOOP) /opt/hadoop/bin/yarn logs -applicationId $(APP_ID)
worker-failure:
	$(COMPOSE) stop datanode1
recover:
	$(COMPOSE) start datanode1
	$(HADOOP) timeout 240 bash -s < scripts/wait_yarn.sh
	$(HADOOP) timeout 300 bash -ec 'for i in $$(seq 1 90); do timeout 10 /opt/hadoop/bin/hdfs dfsadmin -report | grep -q "Live datanodes (3)" && exit 0; sleep 2; done; exit 1'
run-job:
	$(PY) -m scripts.compute_job
inspect-storage:
	$(PY) -m scripts.s3_tools inspect
NOTEBOOK_PATH = $(wildcard ../*/notebooks/$(NOTEBOOK))
run-notebook:
	@test "$(words $(NOTEBOOK_PATH))" = 1 || { echo "Expected exactly one notebook named $(NOTEBOOK)" >&2; exit 1; }
	$(COMPOSE) exec -T jupyter jupyter nbconvert --to notebook --execute /workspace/$(patsubst ../%,%,$(NOTEBOOK_PATH)) --output-dir=/tmp --ExecutePreprocessor.timeout=1200
smoke-hadoop: wordcount
	$(HADOOP) bash -ec 'diff -u <(printf "big\t2\ncloud\t2\ndata\t4\n") <(/opt/hadoop/bin/hdfs dfs -cat /lab/offline-wordcount/part-r-00000)'
smoke-s3:
	$(PY) -m scripts.s3_tools smoke
test: notebook
	$(PY) -m unittest discover -s tests -v
status:
	$(COMPOSE) ps -a
logs:
	$(COMPOSE) logs --tail=100
down:
	$(COMPOSE) down
reset:
	$(COMPOSE) down -v

.PHONY: hive-up hive-down hive-setup hive-formats smoke-hive spark-hdfs-up spark-s3-up smoke-spark-hdfs smoke-spark-s3 iceberg-up smoke-iceberg
hive-up: hadoop-up notebook
	$(COMPOSE) build metastore
	$(COMPOSE) up -d --no-build --wait postgres metastore hiveserver2
	$(PY) -m scripts.hive_client
hive-down:
	$(COMPOSE) stop hiveserver2 metastore postgres
	$(MAKE) hadoop-down
hive-setup:
	$(PY) -m scripts.hive_demo setup
hive-formats:
	$(PY) -m scripts.hive_demo formats
smoke-hive:
	$(PY) -m scripts.hive_demo smoke
spark-hdfs-up: hdfs-up compute-up
spark-s3-up: storage-up compute-up
smoke-spark-hdfs:
	$(PY) -m scripts.spark_smoke --backend hdfs
smoke-spark-s3:
	$(PY) -m scripts.spark_smoke --backend s3
iceberg-up: spark-s3-up
	$(COMPOSE) up -d --wait catalog-db
smoke-iceberg:
	$(PY) -m scripts.iceberg_smoke

.PHONY: config
config:
	$(COMPOSE) config --quiet

.PHONY: hdfs-up
hdfs-up:
	$(COMPOSE) build datanode1
	ENABLE_YARN=false $(COMPOSE) up -d --no-build namenode datanode1 datanode2 datanode3 hdfs-browser
	$(HADOOP) timeout 300 bash -ec 'for i in $$(seq 1 90); do timeout 10 /opt/hadoop/bin/hdfs dfsadmin -report | grep -q "Live datanodes (3)" && exit 0; sleep 2; done; exit 1'
	$(HADOOP) timeout 180 /opt/hadoop/bin/hdfs dfsadmin -safemode wait

# Run core integration checks sequentially to limit peak memory.
.PHONY: smoke-all
smoke-all:
	$(MAKE) config
	$(MAKE) hive-up
	$(MAKE) seed-hdfs COUNT=$(COUNT)
	$(MAKE) smoke-hive
	$(MAKE) storage-up
	$(MAKE) hive-s3-seed COUNT=$(COUNT)
	$(MAKE) smoke-hive-s3
	$(MAKE) compute-up WORKERS=$(WORKERS)
	$(MAKE) smoke-hive-spark
	$(MAKE) hive-down
	$(MAKE) spark-hdfs-up WORKERS=$(WORKERS)
	$(MAKE) smoke-spark-hdfs
	$(MAKE) seed-s3 COUNT=$(COUNT)
	$(MAKE) rdd-analytics BACKEND=both
	$(MAKE) hadoop-down
	$(MAKE) storage-up
	$(MAKE) seed-s3 COUNT=$(COUNT)
	$(MAKE) smoke-spark-s3
	$(MAKE) iceberg-up WORKERS=$(WORKERS)
	$(MAKE) smoke-iceberg
	$(MAKE) test
	$(MAKE) down

# Start Spark alongside Hive/YARN, without changing the existing DataNode mode.
.PHONY: hive-spark-up smoke-hive-spark
hive-spark-up: hive-up
	$(MAKE) compute-up WORKERS=$(WORKERS)
smoke-hive-spark:
	$(PY) -m scripts.hive_spark_smoke

.PHONY: hive-s3-up hive-s3-seed hive-s3-setup smoke-hive-s3
hive-s3-up: hive-up
	$(MAKE) storage-up
hive-s3-seed: seed-hdfs
	$(PY) -m scripts.s3_tools seed
hive-s3-setup:
	$(PY) -m scripts.hive_s3 setup
smoke-hive-s3:
	$(PY) -m scripts.hive_s3 smoke

# Read-only diagnostics; stopped optional services are not errors.
.PHONY: doctor
doctor:
	docker version
	docker compose version
	docker info --format 'CPUs={{.NCPU}} MemoryBytes={{.MemTotal}}'
	$(COMPOSE) config --quiet
	$(COMPOSE) ps -a
	@for service in namenode resourcemanager historyserver; do \
	  if $(COMPOSE) ps --status running --services | grep -qx "$$service"; then \
	    $(COMPOSE) exec -T "$$service" bash -ec 'hostname; timeout 5 getent hosts "$$(hostname)"' || exit 1; \
	  fi; \
	done
	@if $(COMPOSE) ps --status running --services | grep -qx namenode; then $(HADOOP) timeout 20 /opt/hadoop/bin/hdfs dfsadmin -report; fi
	@if $(COMPOSE) ps --status running --services | grep -qx resourcemanager; then $(HADOOP) timeout 20 /opt/hadoop/bin/yarn node -list -all; fi

BACKEND ?= hdfs
.PHONY: rdd-analytics
rdd-analytics:
	$(PY) -m scripts.rdd_analytics --backend $(BACKEND)

.PHONY: deployment-test
deployment-test:
	$(PY) -m scripts.deployment_runner
