#!/bin/sh
# 抽查打码：把视频每 N 帧拼成一张联系表。用法: tools/sheet.sh 视频 输出前缀 [每几帧]
N=${3:-6}
ffmpeg -v error -y -i "$1" -vf "select='not(mod(n\,$N))',scale=384:-2,drawtext=text='%{n}':x=6:y=6:fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.6,tile=6x5" -fps_mode vfr "$2_%02d.jpg"
