"""Verify the ladder against saved frame scores and produce the viewing index."""
import json
from statistics import mean

from targets import DATA, DEST, WORK, TARGETS, digest, probe, packets, score


def main():
    lines = ['# Calibration visuelle AV1 NVENC', '',
             'Les colonnes indiquent les cibles et chaque cellule donne le score mesuré sur toutes les images. '
             'Cliquer sur un score pour ouvrir la copie. Une croix ✗ indique un écart supérieur à 1,5 point.', '',
             '| Original | ' + ' | '.join(map(str,TARGETS)) + ' |', '|---' * 13 + '|']
    all_errors = []
    for i in range(1,16):
        work = WORK / f'{i:02}'
        rows = json.loads((work/'results.json').read_bytes())
        assert [r['target'] for r in rows] == TARGETS
        assert all(a['S']<b['S'] for a,b in zip(rows,rows[1:]))
        src = DATA/rows[0]['source']
        original = probe(src)
        source_hash = digest(src)
        source_pts = packets(src)
        cells = [f'[{src.name}](../{src.name})']
        for r in rows:
            path = DEST/r['file']
            assert source_hash == r['sha256_source'] and digest(path)==r['sha256']
            info = probe(path)
            v = info['streams'][0]
            assert v['codec_name']=='av1' and v['pix_fmt']=='yuv420p10le'
            assert all(v[k]==original['streams'][0][k] for k in ('width','height'))
            for key in ('codec_name','channels','sample_rate'):
                assert [s[key] for s in info['streams'][1:]]==[s[key] for s in original['streams'][1:]]
            pts = packets(path)
            assert len(pts)==len(source_pts)==r['frames']
            assert max(abs(t-pts[0][0]-u+source_pts[0][0]) for (t,_),(u,_) in zip(pts,source_pts))<.002
            log = WORK/r.get('log',f"{i:02}/qp{r['qp']}.json")
            if not log.exists():
                log = WORK/'ceiling'/f'{i:02}'/log.name
            data = json.loads(log.read_bytes())
            assert data['sha256']==r['sha256'] and len(data['scores'])==len(pts)
            assert all(r[k]==value for k,value in score(data['scores']).items())
            error = abs(r['S']-r['target'])
            all_errors.append(error)
            cells.append(f"[{r['S']:.2f}]({r['file']})"+(' ✗' if error>1.5 else ''))
        lines.append('| '+' | '.join(cells)+' |')
        print(i, [round(r['S'],3) for r in rows],flush=True)
    lines += ['', '## Mesure', '',
              'S = 0,75 × M + 0,25 × P10. M est la moyenne des notes VMAF par image. '
              'P10 est la valeur au rang supérieur de 10 % du nombre d’images, après tri croissant. '
              'Les deux flux de mesure sont redimensionnés en bicubique avec le petit côté à 1080 pixels. '
              'Le modèle est vmaf_v1.0.16_3d0h, avec la variante HFR pour la vidéo 12 à 60 images/s. '
              'Les vidéos restent à leur définition et à leur cadence initiales. L’audio est remuxé sans réencodage.',
              '', f'{sum(e<=1.5 for e in all_errors)}/180 copies dans la tolérance. '
              f'Écart absolu moyen de {mean(all_errors):.3f} point. [Mesures détaillées](scores.csv).']
    (DEST/'LISEZ-MOI.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(lines[-1])


if __name__=='__main__':
    main()
