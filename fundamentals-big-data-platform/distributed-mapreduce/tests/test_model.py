import unittest
from app.model import partition,map_output,reduce_outputs
class ModelTest(unittest.TestCase):
    def test_partitions_and_reduction(self):
        parts=[map_output('big data big',2),map_output('data cloud',2)]
        out={}
        for i in range(2):out.update(reduce_outputs(parts,i))
        self.assertEqual(out,{'big':2,'data':2,'cloud':1})
        for p in parts:
            for i,bucket in enumerate(p):
                for key,_ in bucket:self.assertEqual(partition(key,2),i)

    def test_quick_demo_dataset(self):
        from app.demo import dataset
        from app.wordcount import run
        docs=[{'name':str(i),'content':text} for i,text in enumerate(dataset(12))]
        self.assertEqual(run(docs)['result'],{'big':24,'data':12,'cloud':12,'orders':12})
        outputs=[map_output(doc['content'],2) for doc in docs]
        loads=[sum(count for output in outputs for _,count in output[i]) for i in range(2)]
        self.assertEqual(loads,[12,48])
