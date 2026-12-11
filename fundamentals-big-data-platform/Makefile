.DEFAULT_GOAL := help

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
	$(MAKE) infra-test

COMPOSE = docker compose -f shared/docker-compose.yml --profile hadoop --profile s3 --profile spark --profile notebook
HADOOP = $(COMPOSE) exec -T namenode
HDFS = $(HADOOP) /opt/hadoop/bin/hdfs
PY = $(COMPOSE) exec -T jupyter python
COUNT ?= 20000
WORKERS ?= 2
MAPPERS ?= 4
POINTS ?= 10000
NOTEBOOK ?= 01-object-storage.ipynb
.PHONY: notebook hadoop-up hadoop-down storage-up compute-up compute-down seed seed-hdfs seed-s3 wordcount pi yarn-status blocks logs job-logs worker-failure recover infra-test smoke-hadoop smoke-s3 run-job inspect-storage run-notebook down reset status
notebook:
	$(COMPOSE) up -d --build --wait jupyter
hadoop-up:
	ENABLE_YARN=true $(COMPOSE) up -d namenode resourcemanager datanode1 datanode2 datanode3
	$(HADOOP) bash -ec 'for i in $$(seq 1 90); do /opt/hadoop/bin/hdfs dfsadmin -report | grep -q "Live datanodes (3)" && exit 0; sleep 2; done; exit 1'
	$(HADOOP) timeout 180 /opt/hadoop/bin/hdfs dfsadmin -safemode wait
	$(HADOOP) bash -s < shared/scripts/wait_yarn.sh
	$(HDFS) dfs -mkdir -p /tmp /user/hive /warehouse /mr-history/tmp /mr-history/done
	$(HDFS) dfs -chmod 1777 /tmp
	$(COMPOSE) up -d --wait historyserver
hadoop-down:
	$(COMPOSE) stop historyserver resourcemanager datanode1 datanode2 datanode3 namenode
storage-up:
	$(COMPOSE) up -d seaweedfs
	$(MAKE) notebook
	$(PY) -m scripts.s3_tools wait
compute-up:
	$(MAKE) notebook
	$(COMPOSE) up -d --build --scale spark-worker=$(WORKERS) spark-master spark-worker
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
	$(HADOOP) bash -ec '/opt/hadoop/bin/hdfs dfs -rm -r -f /lab/ch7-wordcount; /opt/hadoop/bin/yarn jar /opt/hadoop/share/hadoop/mapreduce/hadoop-mapreduce-examples-3.4.3.jar wordcount /data/ftgo/documents /lab/ch7-wordcount'
	$(HDFS) dfs -cat /lab/ch7-wordcount/part-r-00000
pi:
	$(HADOOP) /opt/hadoop/bin/yarn jar /opt/hadoop/share/hadoop/mapreduce/hadoop-mapreduce-examples-3.4.3.jar pi $(MAPPERS) $(POINTS)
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
	$(HADOOP) bash -s < shared/scripts/wait_yarn.sh
	$(HADOOP) bash -ec 'for i in $$(seq 1 90); do /opt/hadoop/bin/hdfs dfsadmin -report | grep -q "Live datanodes (3)" && exit 0; sleep 2; done; exit 1'
run-job:
	$(PY) -m scripts.compute_job
inspect-storage:
	$(PY) -m scripts.s3_tools inspect
run-notebook:
	$(COMPOSE) exec -T jupyter jupyter nbconvert --to notebook --execute /workspace/notebooks/$(NOTEBOOK) --output-dir=/tmp --ExecutePreprocessor.timeout=1200
smoke-hadoop: wordcount
	$(HADOOP) bash -ec 'diff -u <(printf "big\t2\ncloud\t2\ndata\t4\n") <(/opt/hadoop/bin/hdfs dfs -cat /lab/ch7-wordcount/part-r-00000)'
smoke-s3:
	$(PY) -m scripts.s3_tools smoke
infra-test: notebook
	$(PY) -m unittest discover -s tests -v
status:
	$(COMPOSE) ps -a
logs:
	$(COMPOSE) logs --tail=100
down:
	$(COMPOSE) down
reset:
	$(COMPOSE) down -v

.PHONY: config
config:
	$(COMPOSE) config --quiet

.PHONY: hdfs-up
hdfs-up:
	ENABLE_YARN=false $(COMPOSE) up -d namenode datanode1 datanode2 datanode3
	$(HADOOP) bash -ec 'for i in $$(seq 1 90); do /opt/hadoop/bin/hdfs dfsadmin -report | grep -q "Live datanodes (3)" && exit 0; sleep 2; done; exit 1'
	$(HADOOP) timeout 180 /opt/hadoop/bin/hdfs dfsadmin -safemode wait

# Explicit end-to-end sequence, for a dedicated classroom stack.
.PHONY: smoke-all
smoke-all:
	$(MAKE) config
	$(MAKE) hadoop-up
	$(MAKE) seed-hdfs COUNT=$(COUNT)
	$(MAKE) smoke-hadoop
	$(MAKE) pi MAPPERS=2 POINTS=1000
	$(MAKE) hadoop-down
	$(MAKE) storage-up
	$(MAKE) seed-s3 COUNT=$(COUNT)
	$(MAKE) smoke-s3
	$(MAKE) compute-up WORKERS=$(WORKERS)
	$(MAKE) run-job
	$(MAKE) compute-down
	$(MAKE) inspect-storage
	$(MAKE) infra-test
	$(MAKE) down

.PHONY: help demo-hadoop demo-object-storage demo-decoupled stop-all
help:
	@echo "Choose a lab and follow its README, or use demo-mapreduce, demo-distributed, demo-storage, demo-stream, demo-hadoop, demo-object-storage, demo-decoupled."
demo-hadoop:
	$(MAKE) -C hadoop-yarn-cluster demo
demo-object-storage:
	$(MAKE) -C object-storage-fundamentals demo
demo-decoupled:
	$(MAKE) -C decoupled-storage-compute demo
stop-all: stop-mapreduce stop-distributed stop-storage stop-stream down
