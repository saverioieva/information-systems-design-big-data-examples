import json,sys,time,urllib.request
n=int(sys.argv[1])
for _ in range(90):
    try:
        with urllib.request.urlopen('http://spark-master:8080/json/',timeout=3) as r:d=json.load(r)
        if sum(w.get('state')=='ALIVE' for w in d['workers'])>=n:print('Spark workers ready:',n);break
    except (OSError,ValueError,KeyError):pass
    time.sleep(2)
else:raise SystemExit('Spark workers failed to register')
