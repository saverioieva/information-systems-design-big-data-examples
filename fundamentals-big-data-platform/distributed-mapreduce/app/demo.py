import json,sys,time,urllib.request
from app.wordcount import run
BASE='http://coordinator:8000'
def api(path,data=None,method='GET'):
    req=urllib.request.Request(BASE+path,data=None if data is None else json.dumps(data).encode(),method=method,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=60) as r:return json.load(r)
def dataset(n,skew=False):return [('big '*30+'data' if skew else 'big data cloud orders '+('big '*(i%3))) for i in range(n)]
def submit(n,delay,skew=False):
    docs=dataset(n,skew);jid=api('/jobs',{'documents':docs,'reducers':2,'delay':delay},'POST')['job_id'];api(f'/jobs/{jid}/advance',method='POST');print('job',jid,flush=True);return jid

def wait(jid, compact=False):
    deadline=time.monotonic()+240;last=0;phase=None;last_progress=None
    while time.monotonic()<deadline:
        s=api('/jobs/'+jid)
        if compact:
            progress=(s['state'],s['mapped'],s['reduced'])
            if progress!=last_progress:
                print(f"{s['state']}: map {s['mapped']}/{s['map_total']}, reduce {s['reduced']}/{s['reduce_total']}",flush=True)
                last_progress=progress
        else:print(json.dumps(s),flush=True)
        if s['state']=='complete':return s
        if s['state']!=phase or time.monotonic()-last>30:
            api(f'/jobs/{jid}/advance',method='POST');last=time.monotonic();phase=s['state']
        time.sleep(2)
    raise SystemExit('Job timed out; inspect status and run wait again')
def main():
    a=sys.argv[1]
    if a=='seed':print(json.dumps(dataset(int(sys.argv[2]))[:3]));print('Dataset generator preview; run-job submits generated input.')
    elif a in ('run','submit','skew','quick'):
        n=int(sys.argv[2]);jid=submit(n,float(sys.argv[3]),a=='skew')
        if a!='submit':
            s=wait(jid,compact=a=='quick');expected=run([{'name':str(i),'content':x} for i,x in enumerate(dataset(n,a=='skew'))])['result'];assert s['result']==expected,(s,expected)
            if a=='quick':
                print('Mapper containers used:', ', '.join(s['mapper_workers']))
                print('Final result:', json.dumps(s['result'],sort_keys=True))
                print('Elapsed seconds:', s['elapsed_seconds'])
            print('PASS: equals local baseline')
    else:
        jid=api('/jobs/latest')['job_id'];print(json.dumps(api('/jobs/'+jid),indent=2)) if a=='status' else wait(jid)

if __name__ == '__main__':
    main()
