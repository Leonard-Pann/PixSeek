$ErrorActionPreference = 'Stop'
$ffmpeg = (Resolve-Path 'runtimes/win-x64/native/ffmpeg.exe').Path
$source = (Resolve-Path 'TestDataset/CompressionTest/videos/06_jellyfish_h264_1080p_10mb.mp4').Path
$out = 'artifacts/video-calibration-pilot'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$model = 'runtimes/win-x64/native/models/vmaf_v1.0.16/vmaf_v1.0.16_3d0h.json'
$results = @()
foreach ($q in @(20,26,33)) {
    $encoded = "$out/q$q.mkv"
    $log = "$out/q$q.json"
    $sw = [Diagnostics.Stopwatch]::StartNew()
    & $ffmpeg -nostdin -hide_banner -loglevel error -y -ss 4 -i $source -t 1 -map 0:v:0 -an -c:v av1_nvenc -preset p4 -tune hq -rc vbr -b:v 0 -multipass disabled -rc-lookahead 0 -cq $q -g 120 $encoded
    if ($LASTEXITCODE -ne 0) { throw "encoding failed at q=$q" }
    $sw.Stop(); $encodingSeconds = $sw.Elapsed.TotalSeconds
    $sw.Restart()
    # This source is CFR 2997/100. Reconstruct equal timestamps to avoid
    # Matroska's millisecond time base causing framesync to repeat frames.
    $filter = "[0:v]settb=AVTB,setpts=N/(29.97*TB)[dist];[1:v]settb=AVTB,setpts=N/(29.97*TB)[ref];[dist][ref]libvmaf=model=path='$model':log_fmt=json:log_path='$log':n_threads=4"
    & $ffmpeg -nostdin -hide_banner -loglevel error -i $encoded -ss 4 -t 1 -i $source -lavfi $filter -f null -
    if ($LASTEXITCODE -ne 0) { throw "VMAF failed at q=$q" }
    $sw.Stop()
    $j = Get-Content -Raw $log | ConvertFrom-Json
    $scores = @($j.frames | ForEach-Object { $_.metrics.vmaf } | Sort-Object)
    $results += [pscustomobject]@{ q=$q; encoding_s=[math]::Round($encodingSeconds,3); vmaf_s=[math]::Round($sw.Elapsed.TotalSeconds,3); bytes=(Get-Item $encoded).Length; frames=$scores.Count; mean=$j.pooled_metrics.vmaf.mean; p10=$scores[[math]::Floor(0.1*($scores.Count-1))] }
}
$results | ConvertTo-Json | Set-Content -Encoding utf8 "$out/results.json"
$results | Format-Table -AutoSize
