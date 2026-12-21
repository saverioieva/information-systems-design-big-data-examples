"""Submit isolated applications from Jupyter and retrieve actual results."""
import json
import os
from pathlib import Path
import socket
import subprocess
import urllib.request
from uuid import uuid4

MODES = {'local': ('local[4]', 'client'),
         'standalone': ('spark://spark-master:7077', 'client'),
         'yarn-client': ('yarn', 'client'), 'yarn-cluster': ('yarn', 'cluster')}


def run(mode):
    master, deploy = MODES[mode]
    cmd = ['spark-submit', '--master', master, '--deploy-mode', deploy,
           '--conf', 'spark.dynamicAllocation.enabled=false',
           '--conf', 'spark.executor.cores=1', '--conf', 'spark.executor.memory=512m',
           '--conf', 'spark.driver.memory=512m']
    if deploy == 'client':
        cmd += ['--conf', 'spark.driver.host=jupyter', '--conf', 'spark.driver.bindAddress=0.0.0.0']
    if master == 'yarn':
        cmd += ['--num-executors', '2', '--conf', 'spark.executor.memoryOverhead=384m',
                '--conf', 'spark.driver.memoryOverhead=384m', '--conf', 'spark.yarn.am.memory=512m',
                '--conf', 'spark.yarn.am.memoryOverhead=384m',
                '--conf', 'spark.pyspark.python=/opt/lab-python/bin/python3.11',
                '--conf', 'spark.yarn.appMasterEnv.PYSPARK_PYTHON=/opt/lab-python/bin/python3.11',
                '--conf', 'spark.yarn.populateHadoopClasspath=false',
                '--conf', 'spark.yarn.submit.waitAppCompletion=true']
        if deploy == 'client':
            cmd += ['--conf', 'spark.pyspark.driver.python=/usr/local/bin/python']
        else:
            cmd += ['--conf', 'spark.pyspark.driver.python=/opt/lab-python/bin/python3.11']
    cmd += [str(Path(__file__).with_name('deployment_demo.py'))]
    path = None
    if deploy == 'cluster':
        path = '/tmp/spark-deployment-' + uuid4().hex
        cmd += ['--output', 'hdfs://namenode:8020' + path]
    env = dict(os.environ)
    # Do not inherit the Jupyter image's Python executable for remote workers.
    env.pop('PYSPARK_PYTHON', None)
    env.pop('PYSPARK_DRIVER_PYTHON', None)
    print('Submitting:', ' '.join(cmd), flush=True)
    proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1100)
    if proc.returncode:
        print(proc.stdout)
        raise RuntimeError(f'{mode} failed (exit {proc.returncode})')
    if path:
        url = 'http://namenode:9870/webhdfs/v1' + path + '/part-00000?op=OPEN&user.name=root'
        with urllib.request.urlopen(url, timeout=30) as response:
            result = json.load(response)
        print('Result file:', path)
    else:
        result = json.loads(next(line.split('=', 1)[1] for line in proc.stdout.splitlines()
                                 if line.startswith('DEPLOYMENT_RESULT=')))
    assert result['master'] == master and result['deploy_mode'] == deploy
    assert result['total'] == 78
    if deploy == 'cluster':
        assert result['driver_host'] != socket.gethostname()
    else:
        assert result['driver_host'] == socket.gethostname()
    if mode == 'local':
        assert all(row['host'] == result['driver_host'] for row in result['partitions'])
    else:
        assert all(row['host'] != socket.gethostname() for row in result['partitions'])
    print(json.dumps(result, indent=2))
    return result


if __name__ == '__main__':
    import sys
    for mode in sys.argv[1:] or MODES:
        run(mode)
