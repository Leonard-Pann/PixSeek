"""Inventory verified, locally downloaded video samples; no network access required."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'TestDataset' / 'VideoCalibration' / 'downloads'
PROBE = ROOT / 'runtimes' / 'win-x64' / 'native' / 'ffprobe.exe'
SOURCES = {
    'pattern_720p_30s.mp4': ('samplefiles-pattern', 'https://samplefiles-cdn.com/video/mp4/sample-720p-30s.mp4'),
    'pattern_1080p_60s.mp4': ('samplefiles-pattern', 'https://samplefiles-cdn.com/video/mp4/sample-1080p-60s.mp4'),
    'pattern_4k_av1.mp4': ('samplefiles-pattern', 'https://samplefiles-cdn.com/video/mp4/sample-4k-10s-av1.mp4'),
    'samplelib_30s.mp4': ('samplelib-road', 'https://samplelib.com/mp4/sample-30s.mp4'),
    'samplelib_30s.webm': ('samplelib-road', 'https://samplelib.com/webm/sample-30s-720p.webm'),
}

def main():
    result = []
    for name, (group, url) in SOURCES.items():
        path = DATA / name
        if not path.is_file():
            raise FileNotFoundError(path)
        with path.open('rb') as f:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        p = subprocess.run([str(PROBE), '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)], capture_output=True, text=True, check=True)
        info = json.loads(p.stdout)
        video = next(s for s in info['streams'] if s['codec_type'] == 'video')
        result.append({'filename': name, 'source_group': group, 'url': url, 'sha256': digest, 'bytes': path.stat().st_size, 'duration_s': float(info['format']['duration']), 'container': info['format']['format_name'], 'codec': video['codec_name'], 'width': video['width'], 'height': video['height'], 'fps': video['avg_frame_rate'], 'pixel_format': video.get('pix_fmt'), 'color_transfer': video.get('color_transfer'), 'audio_tracks': sum(s['codec_type'] == 'audio' for s in info['streams'])})
    output = DATA.parent / 'manifest.json'
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'{len(result)} videos; {len(set(x["source_group"] for x in result))} source groups: {output}')

if __name__ == '__main__':
    main()
