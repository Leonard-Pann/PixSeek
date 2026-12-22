"""Measured operations. One worker, CFR 4:2:0, no writes to the input tree."""
import json
import math
import subprocess
import time
from pathlib import Path
from statistics import mean

from prepare import BIN, DATA, FF, FP, OUT, ROOT, probe

CLOCK = time.perf_counter
MODES = ('PL', 'Quality', 'Best')
TARGET = (98, 94, 86)
FLOOR = (96, 90, 80)
GAIN = (.05, .10, .15)
# q0, min, max, step, default configuration
CONFIG = {
    'av1_nvenc': ((20,26,33),10,52,5,'p4/0/0/0/0'),
    'hevc_nvenc': ((17,22,28),10,45,4,'p4/0/0/0/0'),
    'libx265': ((15,18,23),10,45,5,'ultrafast/6'),
    'libvpx-vp9': ((23,30,44),8,55,7,'realtime/6/8/1/1/16'),
}


def options(enc, profile, q, fps, pix, gop):
    fields = profile.split('/')
    if enc.endswith('nvenc'):
        preset, look, spatial, temporal, multi = fields
        s = (f'-preset {preset} -tune hq -rc vbr -b:v 0 -multipass {multi} -rc-lookahead {look} '
             f'-spatial-aq {spatial} -temporal-aq {temporal} -cq {q} -gpu 0')
        pix = 'p010le' if '10' in pix else 'yuv420p'
    elif enc == 'libx265':
        preset, pool = fields
        s = f'-preset {preset} -x265-params pools={pool}:log-level=error -crf {q}'
    else:
        deadline, speed, threads, row, tile, lag = fields
        s = (f'-deadline {deadline} -cpu-used {speed} -threads:v {threads} -row-mt {row} '
             f'-tile-columns {tile} -lag-in-frames {lag} -crf {q} -b:v 0')
    return ['-c:v', enc, *s.split(), '-pix_fmt', pix, '-g', str(round(gop*fps))]


def run(*args, binary=FF):
    start = CLOCK()
    p = subprocess.run([binary, '-v', 'error', *([] if binary == FP else ['-nostdin','-xerror','-y']),
                        *map(str,args)], cwd=ROOT, capture_output=True, timeout=3600)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors='replace')[-1200:])
    return CLOCK()-start, p.stdout


def save(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=True, allow_nan=False))
    tmp.replace(path)


def packets(path):
    _, out = run('-fflags','+genpts','-select_streams','v:0','-show_packets','-show_entries','packet=pts_time,size',
                 '-of','json',path,binary=FP)
    rows = json.loads(out)['packets']
    return sorted((float(r['pts_time']),int(r['size'])) for r in rows)


def aligned(rows, rate, initial_gap=0):
    if not rows or any(abs(t-rows[0][0]-(i+(initial_gap if i else 0))/rate) > .002 for i,(t,_) in enumerate(rows)):
        raise ValueError('PTS non CFR ou décalés')


def quality(scores, weight=.7, percentile=10, stride=1):
    groups = [s[::stride] for s in scores]
    means = list(map(mean, groups))
    low = min(sorted(s)[math.ceil(len(s)*percentile/100)-1] for s in groups)
    return weight*min(means)+(1-weight)*mean(means), low


def measure(row, encoded, ref, scratch, count):
    hfr = row['fps'] >= 50
    name = 'vmaf_v1.0.16' + ('_hfr' if hfr else '')
    folder = OUT if hfr else BIN / 'models' / name
    height = 2160 if min(row['w'], row['h'])>1080 else 1080
    model = (folder/(name+('_1d5h_2160' if height==2160 else '_3d0h')+'.json')).relative_to(ROOT)
    dims = f'-2:{height}' if row['w']>=row['h'] else f'{height}:-2'
    log = (scratch/'vmaf.json').relative_to(ROOT).as_posix()
    normalize = f"scale={dims}:flags=bicubic,settb=AVTB,setpts=N/({row['fps']}*TB)"
    graph = (f'[0:v]{normalize}[d];[1:v]{normalize}[r];[d][r]libvmaf='
             f'model=path={model.as_posix()}:log_fmt=json:log_path={log}:n_threads=10')
    elapsed,_ = run('-i',encoded,'-i',ref,'-lavfi',graph,'-an','-f','null','-')
    scores = [f['metrics']['vmaf'] for f in json.loads((ROOT/log).read_bytes())['frames']]
    if len(scores)!=count:
        raise ValueError(f'VMAF {len(scores)} != {count}')
    return elapsed,scores


def windows(row, n, length, before=.5, after=.25, hard=False):
    fps = row['fps']
    useful, left, right = [round(x*fps) for x in (length,before,after)]
    width = useful + left + right
    frames = row['frames']
    if width>frames:
        raise ValueError('fenêtre trop longue')
    starts = []
    for i in range(n):
        center = round((i+.5)*frames/n)
        if hard:
            # Proxy for a difficult scene: largest compressed packet sum within the stratum.
            sizes = row['packet_sizes']
            step = max(1, fps//4)
            centers = range(round(i*frames/n)+useful//2,round((i+1)*frames/n)-useful//2,step)
            center = max(centers, key=lambda x: sum(sizes[x-useful//2:x-useful//2+useful]),default=center)
        starts.append(min(frames-width,max(0,center-left-useful//2)))
    return starts,width,left,useful


def sample_version(filename):
    # Older MPEG-PS trials sought to the next GOP instead of the requested frame.
    return 2 if Path(filename).suffix.lower() in ('.mpg', '.mpeg') else 1


class Experiment:
    def __init__(self, row, scratch, *, source=None):
        start = CLOCK()
        self.row = dict(row)
        self.scratch = scratch
        self.src = source if source is not None else DATA/'inputs'/row['file']
        self.fps = row['fps']
        pkt = packets(self.src)
        # AVI + MP3 sometimes holds frame 0 for two ticks. All sample centres
        # are after it. Preserve this delay and verify it after remuxing.
        self.gap = int(self.src.suffix=='.avi' and (pkt[1][0]-pkt[0][0])*self.fps>1.5)
        aligned(pkt,self.fps,self.gap)
        self.resync = False
        if self.src.suffix=='.mp4' and row['audio']:
            _, raw = run('-select_streams','a:0','-show_packets','-show_entries','packet=pts_time',
                         '-of','json',self.src,binary=FP)
            pts = [float(p['pts_time']) for p in json.loads(raw)['packets']]
            # The prepared MP4 inputs use 1024-sample AAC frames at 48 kHz.
            self.resync = any(abs(b-a-1024/48000)>.002 for a,b in zip(pts,pts[1:]))
        self.row.update(frames=len(pkt), packet_sizes=[s for _,s in pkt])
        self.detect = CLOCK()-start

    def extract(self, geometry):
        starts,width,left,useful = windows(self.row, **geometry)
        path = self.scratch/'ref.y4m'
        expected = len(starts)*width
        # A seek in MPEG-PS/TS may silently jump to the next GOP or even EOF.
        # Decode these streams in display order, even when seeking gives enough frames.
        sequential = self.src.suffix.lower()=='.ts' or sample_version(self.src)==2
        elapsed = 0
        if not sequential:
            elapsed = self._seek_windows(starts,width,path)
            # Y4M uses one time-base tick per frame. Check before sharing this
            # reference across all encoders, without reading gigabytes of pixels.
            sequential = probe(path)['streams'][0].get('duration_ts')!=expected
        if sequential:
            if any(b-a<width for a,b in zip(starts,starts[1:])):
                raise ValueError('fenêtres superposées en lecture séquentielle')
            expr = '+'.join(f'between(n,{k},{k+width-1})' for k in starts)
            cost,_ = run('-i',self.src,'-an','-vf',f"select='{expr}',settb=1/{self.fps},setpts=N",
                         '-fps_mode','passthrough','-strict','-1',path)
            elapsed += cost
            count = probe(path)['streams'][0].get('duration_ts')
            if count!=expected:
                raise ValueError(f'{self.src.name} : référence de {count} images, attendu {expected}')
        self.ref = path
        self.window = starts,width,left,useful
        return elapsed

    def _seek_windows(self,starts,width,path):
        args = []
        graph = ''
        for i,k in enumerate(starts):
            # Seek slightly before the chosen frame to tolerate container timestamp rounding.
            args.extend(['-ss',str(max(0,(k-.35)/self.fps)), '-threads','2','-i',self.src])
            graph += f'[{i}:v]trim=end_frame={width},setpts=PTS-STARTPTS[v{i}];'
        graph += ''.join(f'[v{i}]' for i in range(len(starts)))+f'concat=n={len(starts)}:v=1:a=0[v]'
        elapsed,_ = run(*args,'-filter_complex',graph,'-map','[v]','-fps_mode','cfr',
                        '-r',self.fps,'-strict','-1',path)
        return elapsed

    def trial(self, enc, profile, q, gop):
        start = CLOCK()
        starts,width,left,useful = self.window
        path = self.scratch/'trial.mkv'
        opts = options(enc,profile,q,self.fps,self.row['pix'],gop)
        elapsed,_ = run('-i',self.ref,*opts,'-an','-force_key_frames',f'expr:eq(mod(n,{width}),0)',path)
        pkt = packets(path)
        aligned(pkt,self.fps)
        if len(pkt)!=len(starts)*width:
            raise ValueError(f'{len(pkt)} images, attendu {len(starts)*width}')
        scoring,all_scores = measure(self.row,path,self.ref,self.scratch,len(pkt))
        slices = [slice(i*width+left,i*width+left+useful) for i in range(len(starts))]
        scores = [all_scores[s] for s in slices]
        size = sum(sum(b for _,b in pkt[s]) for s in slices)
        score,low = quality(scores)
        return dict(q=q,encode=elapsed,scoring=scoring,seconds=CLOCK()-start,bytes=size,
                    container=path.stat().st_size,score=score,low=low,scores=scores,
                    options=opts,window=self.window)

    def final(self, enc, profile, q, gop, audit=False):
        start = CLOCK()
        path = self.scratch/'final.mkv'
        opts = options(enc,profile,q,self.fps,self.row['pix'],gop)
        elapsed,_ = run('-fflags','+genpts','-i',self.src,'-map','0:v:0','-map','0:a?','-map_metadata','0',
                        '-fps_mode:v','passthrough',*opts,*(['-af','aresample=async=1'] if self.resync else []),
                        '-c:a','libopus','-b:a','96k',
                        '-ar','48000','-application','audio','-vbr','on','-frame_duration','20',
                        '-compression_level:a','8',path)
        info = probe(path)
        video = info['streams'][0]
        audio = [s for s in info['streams'] if s['codec_type']=='audio']
        pkt = packets(path)
        aligned(pkt,self.fps,self.gap)
        duration = float(info['format']['duration'])
        if (len(pkt)!=self.row['frames'] or len(audio)!=self.row['audio']
                or any(s['codec_name']!='opus' for s in audio)
                or abs(duration-self.row['duration'])>.25
                or any(video[k]!=self.row[key] for k,key in
                       [('width','w'),('height','h'),('pix_fmt','pix')])):
            raise ValueError('contrôle final')
        run('-i',path,'-map','0','-f','null','-')
        result = dict(encode=elapsed, seconds=CLOCK()-start, bytes=path.stat().st_size,
                      duration=duration, frames=len(pkt),audio_resync=self.resync)
        if audit:
            t,seq = measure(self.row,path,self.src,self.scratch,len(pkt))
            blocks = [seq[i:i+self.fps] for i in range(0,len(seq),self.fps)]
            score,low = quality(blocks)
            result.update(audit_s=t,full_score=score,full_low=low)
        return result

