#!/bin/sh
# Build the peer with the exact witness serial, traffic and TUN adapters.
set -eu
d=$1
src="$d/peer-src/src/flightpeer"
mkdir -p "$src"
cp witness/shared_linux.go witness/slip_linux.go witness/observe_linux.go \
   flight/peer_linux.go "$src/"
GO111MODULE=off GOPATH="$d/peer-src" GOFLAGS=-tags=flightpeer \
   WITNESS_SRC=flightpeer sh witness/build.sh "$d"
