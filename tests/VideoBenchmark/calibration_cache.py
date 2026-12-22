"""Reuse measured operations, never the old quality decisions or total budgets."""
import hashlib
import json
import os
import subprocess
from collections import Counter
from fractions import Fraction

from lab import BIN, FF, FP, OUT, ROOT, Experiment, options, probe, sample_version, save, windows
from prepare import digest
from calibration_plan import band

DATASET = ROOT/'TestDataset/HyperparametreCalibration'
RESULTS = ROOT/'artifacts/HyperparametreCalibration'
GOP = 4
# Local PixSeek dependencies used for the previous run. A changed installation
# uses a fresh namespace and is ineligible for importing the legacy results.
KNOWN = (
    'ad8f211bc894755e0061c55ab280ae00e8d3d4f15a8cc4372b24cfa247b5942e',
    '9df3b0b5275e830961df6d94e1f7a71121a7abd5ff708e9fec8a0b6084a55015',
    '634d36e0502cb797384726cdd1a106a2c207827595a9e4958d3dae1bd517b139',
    'e4cf8c147e1368b35497d772920bc92f98c1ad7853c1033d8a836947f427140e',
    '0371db55d3de81a760125f6d65eb4386f1d38af6cf1d00c2f48158e3596246d4',
    'dcfdfab1c00685c1e5f75b6f1078bb4a44c722654e4de090fa5c66784c75241b',
)


def token(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def environment():
    files = [FF,FP]
    for hfr in ('','_hfr'):
        folder = OUT if hfr else BIN/'models/vmaf_v1.0.16'
        for kind in ('1d5h_2160','3d0h'):
            files.append(folder/f'vmaf_v1.0.16{hfr}_{kind}.json')
    hashes = tuple(digest(p) for p in files)
    try:
        gpu = subprocess.check_output(['nvidia-smi','--query-gpu=name,driver_version',
                                       '--format=csv,noheader'],text=True,timeout=10).strip()
    except (OSError,subprocess.SubprocessError):
        gpu = ''
    cpu = os.environ.get('PROCESSOR_IDENTIFIER','')
    legacy_ok = hashes==KNOWN and gpu=='NVIDIA GeForce RTX 5070, 621.47' and os.cpu_count()==12
    return dict(binary_models=hashes,gpu=gpu,cpu=cpu,threads=os.cpu_count(),
                machine=os.environ.get('COMPUTERNAME'),schema=1),legacy_ok


def inventory():
    files = sorted(p for p in DATASET.iterdir() if p.is_file() and p.suffix.lower() in
                   ('.avi','.mp4','.ts','.mov','.webm','.mpg','.mkv','.wmv','.m4v','.mpeg'))
    if len(files)!=30:
        raise ValueError(f'30 vidéos attendues dans {DATASET}, trouvé {len(files)}')
    old = {}
    for p in OUT.glob('input-*.json'):
        r = json.loads(p.read_bytes())
        old[r['sha256']] = r
    rows = []
    for path in files:
        sha = digest(path)
        if sha in old:
            r = old[sha]
            info = {k:r[k] for k in ('fps','w','h','duration','pix','audio','codec')}
        else:
            meta = probe(path)
            videos = [s for s in meta['streams'] if s['codec_type']=='video']
            audios = [s for s in meta['streams'] if s['codec_type']=='audio']
            if len(videos)!=1 or len(audios)+1!=len(meta['streams']):
                raise ValueError(f'Pistes non prises en charge pour ce banc : {path.name}')
            v = videos[0]
            fps = Fraction(v['avg_frame_rate'])
            if (fps.denominator!=1 or not 1<=fps<=60 or v['pix_fmt'] not in ('yuv420p','yuv420p10le')
                    or v.get('color_transfer') in ('smpte2084','arib-std-b67')):
                raise ValueError(f'Entrée hors du corpus SDR CFR : {path.name}')
            info = dict(fps=int(fps),w=v['width'],h=v['height'],pix=v['pix_fmt'],
                        duration=float(meta['format']['duration']),audio=len(audios),codec=v['codec_name'])
        rows.append(dict(info,file=path.name,sha256=sha,size=path.stat().st_size,
                         band=band(info['duration']),legacy_id=old.get(sha,{}).get('id')))
    if len({r['sha256'] for r in rows})!=30:
        raise ValueError('Le corpus contient des doublons')
    return rows


def legacy_index(rows):
    by_sha = {r['sha256']:[] for r in rows}
    # Reference first gives a stable tie break if the same q was run twice.
    for path in sorted(OUT.glob('*/*.json'),key=lambda p:(p.parent.name!='reference',str(p))):
        if path.parent.name in ('pilot','holdout','smoke') or path.parent.name.startswith('tmp'):
            continue
        r = json.loads(path.read_bytes())
        if (r.get('sha256') in by_sha and r.get('gop')==GOP
                and not r.get('error') and 'reused' not in r and 'geometry' in r):
            by_sha[r['sha256']].append(r)
    return by_sha


def duration(row,geo):
    n,length = geo
    fps = row['fps']
    return n*(round(length*fps)+round(.5*fps)+round(.25*fps))/fps


class Measurements:
    """One source, one raw Y4M at a time. Cache keys omit search-only parameters."""
    def __init__(self,row,scratch,cache_dir,previous,readonly=False):
        self.row = row
        self.sample_version = sample_version(row['file'])
        self.x = Experiment(row,scratch,source=DATASET/row['file'])
        self.directory = cache_dir/row['sha256']
        if not readonly:
            self.directory.mkdir(parents=True,exist_ok=True)
        self.active = None
        self.memory = {}
        self.costs = {}
        self.counts = Counter()
        for path in sorted(self.directory.glob('*.json')):
            entry = json.loads(path.read_bytes())
            key = tuple(entry['key'])
            if key[0]=='trial' and entry.get('sample_version',1)!=self.sample_version:
                continue
            self.memory[key] = (entry['data'],'cache')
            if key[0]=='trial':
                self.costs.setdefault(key[1:3],entry['extract'])
        for r in previous:
            self.import_record(r)

    def import_record(self,r):
        if r['sha256']!=self.row['sha256'] or r['gop']!=GOP:
            return
        g = r['geometry']
        geo = (g['n'],g['length'])
        regular = not g.get('hard') and g.get('before',.5)==.5 and g.get('after',.25)==.25
        trials = r.get('raw',[r])
        for t in trials:
            key = (r['enc'],r['profile'],t['q'])
            if t['options']!=options(*key,self.row['fps'],self.row['pix'],GOP):
                continue
            if regular and self.sample_version==1:
                win = windows(self.x.row,n=geo[0],length=geo[1])
                if (list(win)==t['window'] and len(t['scores'])==geo[0]
                        and all(len(seq)==win[-1] for seq in t['scores'])):
                    self.memory.setdefault(('trial',*geo,*key),(t,'historique'))
                    self.costs.setdefault(geo,r['extract'])
            final = r.get('final')
            if (final and t['q']==r['best']['q'] and final['frames']==self.x.row['frames']
                    and final.get('audio_resync',False)==self.x.resync):
                self.memory.setdefault(('final',*key),(final,'historique'))

    def prepare(self,geo):
        if self.active!=geo:
            self.active = None
            elapsed = self.x.extract(dict(n=geo[0],length=geo[1]))
            self.costs.setdefault(geo,elapsed)
            self.active = geo

    def initial(self,geo):
        if geo not in self.costs:
            self.prepare(geo)
        return self.x.detect+self.costs[geo]

    def get(self,case,q,final=False):
        geo = case.geometry
        opts = (case.enc,case.profile,q)
        key = ('final',*opts) if final else ('trial',*geo,*opts)
        if key in self.memory:
            data,origin = self.memory[key]
        else:
            if final:
                data = self.x.final(*opts,GOP)
            else:
                self.prepare(geo)
                data = self.x.trial(*opts,GOP)
            # Keep the full input hash, shorten only the operation ID for Windows paths.
            entry = dict(key=key,data=data,extract=self.costs.get(geo))
            cache_id = key
            if not final:
                entry['sample_version'] = self.sample_version
                if self.sample_version!=1:
                    cache_id = (*key,self.sample_version)
            save(self.directory/(token(cache_id)[:32]+'.json'),entry)
            origin = 'mesure'
            self.memory[key] = (data,'cache')
        self.counts[key[0],origin] += 1
        return data,origin
