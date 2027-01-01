#!/bin/sh
# usage: make_video.sh OUT_DIR  (side view on the left, three-quarter on the right, loop played twice)
ffmpeg -loglevel error -y -framerate 24 -i "$1/frames/side_%04d.png" -framerate 24 -i "$1/frames/front34_%04d.png" \
  -filter_complex "[0][1]hstack,loop=loop=1:size=96,setpts=N/24/TB" -r 24 -c:v libx264 -pix_fmt yuv420p "$1/crouch_walk.mp4"
