#!/usr/bin/env bash
# Gabungkan frame + audio + subtitle -> output/peluit_jam_satu_pagi_v2.mp4
set -e
cd "$(dirname "$0")/.."
DUR=$(python3 -c "import json;print(json.load(open('build/audio/timeline.json'))['total'])")
FO=$(python3 -c "print(round($DUR-0.9,2))")
ffmpeg -y -v error -stats -framerate 30 -i build/frames/f_%04d.png -i build/audio/mix.wav \
  -vf "colorbalance=rs=-0.03:bs=0.05:rh=0.03:bh=-0.02,eq=saturation=1.18:brightness=0.015:contrast=1.04,vignette=PI/6,subtitles=build/captions.ass:fontsdir=assets/fonts,fade=t=in:st=0:d=0.5,fade=t=out:st=$FO:d=0.9" \
  -af "loudnorm=I=-14:TP=-1.5:LRA=11" \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 -shortest -movflags +faststart \
  output/peluit_jam_satu_pagi_v2.mp4
echo "OK -> output/peluit_jam_satu_pagi_v2.mp4"
