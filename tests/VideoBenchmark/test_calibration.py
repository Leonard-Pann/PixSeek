import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from calibrate import execute, key, restore
from calibration_cache import Measurements
from calibration_plan import CONFIG, TARGETS, band, cases, evaluate, search
from calibration_report import export, recommend, summarize
from lab import Experiment, options, sample_version


def trial(q,s=93):
    return dict(q=q,scores=[[s]*12,[s]*12],bytes=1000-q*10,seconds=1,encode=.1,scoring=.8)


class Bank:
    def initial(self,geo):
        return .25

    def get(self,c,q,final=False):
        if final:
            return dict(bytes=900000,encode=3,seconds=4),'cache'
        return trial(q,TARGETS[c.mode]),'historique'


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(file='demo.mp4',size=1000000,duration=40,fps=24,w=1920,h=1080,audio=0,band=0,
                      sha256='a'*64,pix='yuv420p')
        self.pl,self.quality,self.best=list(cases('av1_nvenc',0))[:3]

    def test_mpeg_windows_and_short_seek_fallback(self):
        x=Experiment.__new__(Experiment)
        x.scratch=Path('scratch')
        x.row=dict(self.row,fps=25,frames=1000)
        x.fps=25
        geo=dict(n=8,length=1)
        def metadata(n):
            return dict(streams=[dict(duration_ts=n)])
        with patch('lab.run',return_value=(1,b'')) as run,patch('lab.probe') as probe:
            x.src=Path('24.MPG')
            probe.return_value=metadata(344)
            self.assertEqual(x.extract(geo),1)
            self.assertEqual(run.call_count,1)
            self.assertNotIn('-ss',run.call_args.args)
            self.assertIn('between(n,914,956)',run.call_args.args[4])
            x.src=Path('demo.mp4')
            probe.side_effect=[metadata(301),metadata(344)]
            self.assertEqual(x.extract(geo),2)
            self.assertIn('-ss',run.call_args_list[-2].args)
            self.assertNotIn('-ss',run.call_args.args)
            probe.side_effect=[metadata(301),metadata(301)]
            with self.assertRaisesRegex(ValueError,'301 images, attendu 344'):
                x.extract(geo)

    def test_mpeg_resume_replaces_only_affected_samples(self):
        row=dict(self.row,file='24.mpg')
        with tempfile.TemporaryDirectory() as d,patch('calibration_cache.Experiment') as cls:
            root=Path(d)
            journal=root/'mesures.jsonl'
            old=execute(row,self.pl,Bank())
            old.pop('sample_version')
            journal.write_text(json.dumps(old)+'\n'+json.dumps(dict(old,file='demo.mp4'))+'\n')
            self.assertEqual([k[0] for k in restore(journal)],['demo.mp4'])
            new=execute(row,self.pl,Bank())
            with journal.open('a') as fp:
                fp.write(json.dumps(new)+'\n')
            self.assertEqual(restore(journal)[key(new)]['sample_version'],sample_version('24.mpg'))
            with patch('calibration_cache.sample_version',return_value=1):
                cls.return_value.extract.return_value=1
                cls.return_value.trial.return_value=trial(26)
                cls.return_value.final.return_value=dict(bytes=100,seconds=10,encode=9)
                bank=Measurements(row,root,root,[])
                bank.get(self.pl,26)
                bank.get(self.pl,26,True)
            bank=Measurements(row,root,root,[])
            self.assertFalse(bank.costs)
            self.assertEqual(bank.get(self.pl,26,True)[1],'cache')
            self.assertEqual(bank.get(self.pl,26)[1],'mesure')
            self.assertEqual(Measurements(row,root,root,[]).get(self.pl,26)[1],'cache')

    def test_bins(self):
        self.assertEqual([band(t) for t in (21,60,61,300,301,900)], [0,0,1,1,2,2])
        for t in (3,20,901):
            with self.assertRaises(ValueError):
                band(t)

    def test_single_factor_and_encoders(self):
        for e in CONFIG:
            for g in range(3):
                plan=list(cases(e,g))
                ids=set()
                for c in plan:
                    ids.add((c.factor,c.value,c.mode))
                    changes=[k for k in c.p if c.p[k]!=plan[0].p[k]]
                    self.assertEqual(changes,[] if c.factor=='reference' else [c.factor])
                    self.assertLessEqual(c.p['min'],c.start)
                    self.assertLessEqual(c.start,c.p['max'])
                    opts=options(e,c.profile,c.start,24,'yuv420p',4)
                    self.assertNotIn('constqp',opts)
                    if e.endswith('nvenc'):
                        self.assertEqual(opts[opts.index('-rc')+1],'vbr')
                        self.assertEqual(opts[opts.index('-tune')+1],'hq')
                        self.assertEqual(opts[opts.index('-multipass')+1],'0')
                    else:
                        self.assertIn('-crf',opts)
                self.assertEqual(len(plan),len(ids))
                self.assertEqual(plan[0].profile,CONFIG[e][-1])

    def test_global_score_no_extra_floor(self):
        t=trial(25)
        t['scores']=[[100]*10,[80]+[100]*9]
        r=evaluate(t,dict(target=91))
        self.assertEqual((r['M'],r['P10'],r['score']),(99,100,99.25))
        self.assertGreater(r['margin'],0)
        self.assertEqual(evaluate(trial(1,90.999),dict(target=91))['margin']<0,True)

    def test_pixel_budget_and_fixed_step(self):
        c=self.quality
        c.p=dict(c.p,C=5,S=1.5)
        scores={33:88,38:84}
        r=search(self.row,c,0,7,lambda q:trial(q,scores[q]))
        self.assertEqual(r['budget'],53)
        self.assertEqual(r['best']['q'],33)
        self.assertEqual(r['stop'],'encadré')
        self.assertAlmostEqual(r['search'],.4)
        uhd=dict(self.row,w=3840,h=2160,fps=60)
        self.assertEqual(search(uhd,c,0,7,trial)['budget'],485)
        c.p['S']=0
        self.assertEqual(search(self.row,c,4,7,trial)['stop'],'budget')

    def test_copy_and_times(self):
        rows=[execute(self.row,c,Bank()) for c in (self.pl,self.quality,self.best)]
        self.assertEqual([r['gain'] for r in rows],[10,10,0])
        self.assertAlmostEqual(rows[1]['total'],4.45)
        rows[0].update(output=None,encode=0,gain=0,total=1,size=500000,duration=20)
        stats=summarize(rows)
        self.assertAlmostEqual(stats['encode_min'],4.5)
        self.assertAlmostEqual(stats['total_min'],(3+2*4.45*1.5)/3)
        self.assertAlmostEqual(stats['gain'],100/30)

    def test_skip_before_final(self):
        bank=Bank()
        # 740 bytes for 24 useful frames at 24 fps and one 96 kbit/s track.
        size=40*(740+12000)
        with patch.object(bank,'get',wraps=bank.get) as get:
            for actual in (size,size-1):
                r=execute(dict(self.row,audio=1,size=actual),self.pl,bank)
                self.assertEqual(r['estimate'],size)
                self.assertEqual(r['decision'],'taille estimée excessive')
                self.assertEqual((r['output'],r['gain']),(None,0))
            self.assertEqual(get.call_count,2)
        with patch.object(bank,'get',return_value=(trial(26,60),'cache')) as get:
            r=execute(self.row,self.pl,bank)
            self.assertEqual(r['decision'],'cible non atteinte')
            self.assertTrue(all(not call.kwargs.get('final') for call in get.call_args_list))

    def test_cache_identity_and_resume(self):
        with tempfile.TemporaryDirectory() as d,patch('calibration_cache.Experiment') as cls:
            root=Path(d)
            x=cls.return_value
            x.extract.return_value=1
            x.trial.return_value=trial(26)
            x.final.return_value=dict(bytes=100,seconds=10,encode=9)
            bank=Measurements(self.row,root,root,[])
            bank.get(self.pl,26)
            bank.get(self.quality,26)
            self.assertEqual(x.trial.call_count,1)
            bank.get(self.pl,26,True)
            c=self.quality
            c.p=dict(c.p,n=8)
            bank.get(c,26)
            bank.get(c,26,True)
            self.assertEqual(x.trial.call_count,2)
            self.assertEqual(x.final.call_count,1)
            other=Measurements(self.row,root,root,[])
            self.assertEqual(other.get(c,26)[1],'cache')
            self.assertEqual(other.get(c,26,True)[1],'cache')
            c.p['preset']='p2'
            self.assertEqual(other.get(c,26)[1],'mesure')

    def test_history_checks(self):
        with tempfile.TemporaryDirectory() as d,patch('calibration_cache.Experiment') as cls:
            cls.return_value.row=dict(self.row,frames=960)
            from lab import windows
            t=trial(26)
            c=self.pl
            t.update(window=list(windows(cls.return_value.row,4,1)),scores=[[90]*24]*4,
                     options=options(c.enc,c.profile,26,24,'yuv420p',4))
            r=dict(sha256=self.row['sha256'],enc=c.enc,profile=c.profile,gop=4,
                   geometry=dict(n=4,length=1),extract=.3,raw=[t])
            bad=[dict(r,sha256='x'),dict(r,gop=2),dict(r,geometry=dict(n=4,length=1,hard=True)),
                 dict(r,raw=[dict(t,options=[])]),dict(r,raw=[dict(t,window=[])])]
            bank=Measurements(self.row,Path(d),Path(d),bad)
            self.assertFalse(bank.memory)
            bank.import_record(r)
            self.assertEqual(bank.get(c,26)[1],'historique')

    def test_journal_and_export(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            axes=['C','q0']
            records=[execute(self.row,c,Bank()) for c in cases('av1_nvenc',0,axes)]
            file=folder/'mesures.jsonl'
            file.write_bytes((''.join(json.dumps(r)+'\n' for r in records)+'{"error":').encode())
            self.assertEqual(set(restore(file)),set(map(key,records)))
            export(folder,[self.row],['av1_nvenc'],axes,records,len(records))
            detail=(folder/'parcours.csv').read_bytes()
            export(folder,[self.row],['av1_nvenc'],axes,list(restore(file).values()),len(records))
            self.assertEqual(detail,(folder/'parcours.csv').read_bytes())
            text=(folder/'rapport.md').read_text(encoding='utf-8')
            self.assertIn('Terminé',text)
            self.assertIn('Budget fixe',text)
            self.assertIn('Estimation',text)

    def test_winner_requires_budget_and_matched_samples(self):
        values=[(10,dict(n=30,errors=0,worst_budget_delta=1,gain=99,total_min=40)),
                (15,dict(n=30,errors=0,worst_budget_delta=-1,gain=50,total_min=32)),
                (20,dict(n=30,errors=0,worst_budget_delta=-1,gain=49.8,total_min=20))]
        self.assertEqual(recommend(values,30),'20')
        self.assertEqual(recommend(values,31),'incomplet')
        values[1][1]['errors']=1
        self.assertEqual(recommend(values,30),'incomplet')


if __name__=='__main__':
    unittest.main()
