import json
import unittest
from pathlib import Path
from statistics import mean

from lab import quality, aligned, windows, CONFIG, options
from prepare import PLAN
from search import optimize, policy, geometry
from study import profiles, qgrid, alternatives, replay


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(duration=40, fps=30, frames=1200, audio=1)
        self.enc = 'hevc_nvenc'

    def run_search(self, scores, **kwargs):
        p = policy(self.row,self.enc,1,**kwargs)
        def trial(q):
            return dict(q=q,scores=[[scores[q]]],bytes=100-q,seconds=1,encode=.1)
        return optimize(self.row,self.enc,p,0,7,trial)

    def test_quality(self):
        self.assertAlmostEqual(94,quality([[93],[97],[99]])[0])
        self.assertEqual(0,quality([list(range(10))])[1])
        self.assertEqual(1,quality([list(range(10))],percentile=20)[1])

    def test_bisection(self):
        r = self.run_search({22:96,26:91,24:95,25:93})
        self.assertEqual('encadré',r['stop'])
        self.assertEqual(24,r['best']['q'])
        self.assertEqual(4,r['search'])

    def test_below(self):
        r = self.run_search({22:89,18:91,14:92,10:93})
        self.assertIsNone(r['best'])
        self.assertEqual('borne',r['stop'])

    def test_above(self):
        r = self.run_search({22:100,26:97,30:94.5})
        self.assertEqual('cible',r['stop'])
        self.assertEqual(30,r['best']['q'])

    def test_budget(self):
        r = self.run_search({22:99},base=0,speed=100)
        self.assertEqual('budget',r['stop'])
        self.assertEqual(22,r['best']['q'])

    def test_marginal(self):
        r = self.run_search({22:99,26:96},marginal=.1)
        self.assertEqual('gain',r['stop'])

    def test_nonmonotonic_size_and_p10(self):
        def trial(q):
            return dict(q=q,scores=[[96]*8+([88]*2 if q==30 else [96]*2)],
                        bytes=100+q,seconds=1,encode=.1)
        r = optimize(self.row,self.enc,policy(self.row,self.enc,1,limit=3,marginal=0),0,7,trial)
        self.assertEqual(22,r['best']['q'])
        self.assertEqual('gain',r['stop'])
        d = trial(30)
        d['scores'] = [[99]*8+[89]*2]
        r = optimize(self.row,self.enc,policy(self.row,self.enc,1,limit=1),0,7,lambda _:d)
        self.assertIsNone(r['best'])

    def test_missing_replay(self):
        r = dict(enc=self.enc,raw=[],detect=.1,extract=.1,sample_s=7)
        self.assertIsNone(replay(self.row,r,policy(self.row,self.enc,1)))

    def test_windows(self):
        self.assertEqual(dict(n=5,length=1),geometry(self.row,0))
        starts,width,left,useful = windows(self.row,**geometry(self.row,1))
        self.assertEqual([120,420,720,1020],starts)
        self.assertEqual((53,15,30),(width,left,useful))
        self.assertEqual(dict(n=10,length=1.5),geometry(dict(duration=301),0))

    def test_timing(self):
        aligned([(0,2),(.067,2),(.1,2)],30,1)
        with self.assertRaises(ValueError):
            aligned([(0,2),(.067,2),(.1,2)],30)

    def test_design(self):
        for enc,(qs,lo,hi,step,profile) in CONFIG.items():
            for mode in range(3):
                grid = qgrid(enc,mode)
                self.assertIn(qs[mode],grid)
                self.assertTrue(all(lo<=q<=hi for q in grid))
                self.assertGreater(len(list(alternatives(self.row,enc,mode))),50)
            for p,gop in profiles(enc):
                self.assertIn(str(gop*30),options(enc,p,qs[1],30,'yuv420p',gop))

    def test_corpus(self):
        a = json.loads(Path(__file__).with_name('sources.json').read_bytes())
        self.assertEqual(len(PLAN),60)
        self.assertEqual(len(set(v['source'] for v in a)),60)
        self.assertEqual([v['id'] for v in a],list(range(1,61)))


if __name__ == '__main__':
    unittest.main()
