import unittest
from app.wordcount import run, map_fn
class WordCountTest(unittest.TestCase):
    def test_pipeline_and_combiner(self):
        docs=[{'name':'a','content':'Big data big.'},{'name':'b','content':'Data cloud'}]
        a,b=run(docs),run(docs,True)
        self.assertEqual(a['result'],{'big':2,'data':2,'cloud':1})
        self.assertEqual(a['result'],b['result'])
        self.assertLess(b['shuffled_pairs'],a['shuffled_pairs'])
    def test_empty(self):
        self.assertEqual(run([])['result'],{})
        self.assertEqual(map_fn('x','!?'),[])

    def test_quick_demo_against_mock_api(self):
        from unittest.mock import patch
        from app import demo
        docs=[{'name':n,'content':t} for n,t in demo.SAMPLES]
        expected=run(docs)
        with patch.object(demo,'call',side_effect=[{}, {}, {}, docs, expected, expected['groups'], expected['result']]) as call, patch('builtins.print'):
            demo.demo()
        self.assertEqual(call.call_count,7)
        self.assertEqual(expected['result'],{'data':4,'big':2,'cloud':2})
