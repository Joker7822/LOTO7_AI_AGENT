#!/usr/bin/env bash
# One local timestamp, including the weekday. Do not interrupt an active checkpoint.
set -eu
stamp=${1:-$(TZ=Asia/Tokyo date +%u%H%M)}
[[ "$stamp" =~ ^[1-7][0-2][0-9][0-5][0-9]$ ]] || exit 0
(( 10#$stamp >= 51245 && 10#$stamp < 51705 ))
