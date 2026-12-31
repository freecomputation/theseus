#!/bin/sh
set -eu
d=$1
case $2 in relay|warm) ;; *) exit 1 ;; esac
sh vm/build.sh "$d" preempt "$2"
sh vm/iso.sh "$d" "$2"
sh witness/build.sh "$d"
