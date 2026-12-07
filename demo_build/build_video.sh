#!/bin/bash
# Assemble the RWA premium tracker demo video: 7 still segments +
# narration, then concat. Same approach as the screener demo.
set -e
cd ~/workspace/crypto/rwa-tracker/demo_build

declare -a IMG=(shot1_title.png shot2_terminal.png shot3_dashboard.png shot4_history.png shot5_endpoints.png shot6_json.png shot7_close.png)

for i in 1 2 3 4 5 6 7; do
  A=$(ffprobe -v error -show_entries format=duration -of csv=p=0 nar${i}.mp3)
  D=$(python3 -c "print(f'{$A + 0.5:.3f}')")
  OUT=$(python3 -c "print(f'{$D - 0.3:.3f}')")
  ffmpeg -y -v error -loop 1 -framerate 30 -i "${IMG[$((i-1))]}" -i nar${i}.mp3 \
    -filter_complex "[0:v]fade=t=in:st=0:d=0.3,fade=t=out:st=${OUT}:d=0.3,format=yuv420p[v]" \
    -map "[v]" -map 1:a -t "$D" -c:v libx264 -preset medium -crf 23 \
    -c:a aac -b:a 128k -movflags +faststart part${i}.mp4
  echo "part${i} done (${D}s)"
done

printf "file 'part1.mp4'\nfile 'part2.mp4'\nfile 'part3.mp4'\nfile 'part4.mp4'\nfile 'part5.mp4'\nfile 'part6.mp4'\nfile 'part7.mp4'\n" > concat.txt
ffmpeg -y -v error -f concat -safe 0 -i concat.txt -c copy ../demo-video.mp4
echo "assembled"
ffprobe -v error -show_entries format=duration,size -show_entries stream=codec_name,width,height,r_frame_rate -of default=noprint_wrappers=1 ../demo-video.mp4
