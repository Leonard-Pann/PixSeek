"""Rebuild independent CFR test inputs. Run from the repository root."""
import hashlib
import json
import subprocess
from pathlib import Path
from fractions import Fraction

HERE = Path(__file__).parent
ROOT = HERE.resolve().parents[1]
BIN = ROOT / 'runtimes/win-x64/native'
FF = BIN / 'ffmpeg.exe'
FP = BIN / 'ffprobe.exe'
DATA = ROOT / 'TestDataset/VideoCalibration'
OUT = ROOT / 'artifacts/VideoBench'


def probe(path):
    return json.loads(subprocess.check_output([FP, '-v', 'error', '-show_streams',
                                               '-show_format', '-of', 'json', path]))


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fetch(url, path, size=None):
    import requests
    if path.exists() and (not size or path.stat().st_size == size):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.part')
    with requests.get(url, stream=True, timeout=90, headers={
            'User-Agent': 'PixSeekVideoBench/1.0 (video codec benchmark; https://github.com/Tartiflettopolys/PixSeek)'}) as r:
        r.raise_for_status()
        with tmp.open('wb') as f:
            for block in r.iter_content(262144):
                f.write(block)
    if size and tmp.stat().st_size != size:
        raise ValueError(url)
    tmp.replace(path)


def hfr_models():
    for suffix in ('3d0h', '1d5h_2160'):
        name = f'vmaf_v1.0.16_hfr_{suffix}.json'
        fetch('https://raw.githubusercontent.com/Netflix/vmaf/master/model/vmaf_v1.0.16_hfr/' + name,
              OUT / name)


# Encoders here create test inputs only. The benchmark reads them as immutable sources.
FORMATS = {
    'a': ('mp4', 'h264_nvenc -preset p4 -b:v 0 -cq 17', 'aac'),
    'b': ('mov', 'h264_nvenc -preset p4 -b:v 0 -cq 24', 'aac'),
    'c': ('mkv', 'hevc_nvenc -preset p4 -b:v 0 -cq 24', 'libopus'),
    'd': ('mp4', 'av1_nvenc -preset p4 -b:v 0 -cq 30', 'aac'),
    'e': ('avi', 'mpeg4 -q:v 4', 'libmp3lame'),
    'f': ('mpg', 'mpeg2video -q:v 4', 'mp2'),
    'g': ('webm', 'libvpx-vp9 -b:v 0 -crf 34 -deadline realtime -cpu-used 7 -row-mt 1', 'libopus'),
    'h': ('ts', 'h264_nvenc -preset p4 -b:v 0 -cq 22', 'aac'),
    'i': ('mp4', 'hevc_nvenc -preset p4 -b:v 0 -cq 19 -tag:v hvc1', 'aac'),
    'j': ('webm', 'libvpx -b:v 0 -crf 20 -deadline realtime -cpu-used 6', 'libopus'),
    'k': ('mkv', 'av1_nvenc -preset p4 -b:v 0 -cq 21', 'libopus'),
    'l': ('wmv', 'wmv2 -q:v 5', 'wmav2'),
    'm': ('mpg', 'mpeg1video -q:v 5', 'mp2'),
}
PLAN = 'eagbcafidh' 'ajbmekilag' 'cahfdbgkae' 'ibjacegdbh' 'daiembgcak' 'cegaidkaba'


def prepare(row):
    i = row['id']
    raw = DATA / 'commons' / str(i)
    fetch(row['url'], raw, row['bytes'])
    ext, enc, audio = FORMATS[PLAN[i-1]]
    dst = DATA / 'inputs' / f'{i:02}.{ext}'
    dst.parent.mkdir(exist_ok=True, parents=True)
    info = probe(raw)
    v = next(s for s in info['streams'] if s['codec_type'] == 'video')
    fps = float(Fraction(v['avg_frame_rate'] if v['avg_frame_rate'] != '0/0' else v['r_frame_rate']))
    rate = min((15, 20, 24, 25, 30, 50, 60), key=lambda x: abs(x-fps))
    if ext == 'mpg':
        rate = 25
    ten = i in (9, 17, 21, 28, 31, 39, 43, 55, 57)
    pix = 'p010le' if ten else 'yuv420p'
    vf = f'fps={rate},scale=trunc(iw/2)*2:trunc(ih/2)*2,format={pix}'
    args = ['-i', str(raw), '-map', '0:v:0', '-map', '0:a?', '-vf', vf,
            '-c:v', *enc.split(), '-g', str(rate*4), '-c:a', audio,
            '-ar', '48000', '-b:a', '192k', '-ac', '2']
    if not dst.exists():
        tmp = dst.with_name('temp-' + dst.name)
        subprocess.run([FF, '-nostdin', '-v', 'error', '-y', *args, tmp], check=True)
        tmp.replace(dst)
    output = probe(dst)
    video = output['streams'][0]
    duration = float(output['format']['duration'])
    assert 30 <= duration <= 600, duration
    return dict(row, raw_sha256=digest(raw), sha256=digest(dst), file=dst.name,
                split='validation' if i % 4 == 0 else 'calibration',
                codec=video['codec_name'], w=video['width'], h=video['height'],
                pix=video['pix_fmt'], fps=rate, duration=duration, size=dst.stat().st_size,
                audio=sum(s['codec_type']=='audio' for s in output['streams']))


if __name__ == '__main__':
    import sys
    OUT.mkdir(exist_ok=True, parents=True)
    hfr_models()
    rows = json.loads((HERE / 'sources.json').read_text())
    assert len(PLAN) == len(set(r['source'] for r in rows)) == len(rows) == 60
    for row in rows:
        if '--local' in sys.argv and not (DATA/'commons'/str(row['id'])).exists():
            continue
        try:
            item = prepare(row)
            print(item['file'], item['codec'], item['pix'], item['fps'], item['duration'], flush=True)
            (OUT / f"input-{row['id']:02}.json").write_text(json.dumps(item, indent=2))
        except Exception as exc:
            print(row['id'], 'ERROR', repr(exc), flush=True)
    if len(list(OUT.glob('input-*.json'))) != 60:
        sys.exit(1)
