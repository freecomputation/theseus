package main

import (
	"os"
	"strings"
	"syscall"
)

var disk = "/dev/nvme0n1"

const role = 1

func refresh(f *os.File) error {
	// BLKFLSBUF drops cached raw block pages before reading a peer's commit.
	_, _, errno := syscall.Syscall(syscall.SYS_IOCTL, f.Fd(), 0x1261, 0)
	if errno != 0 {
		return errno
	}
	return nil
}

func release() (string, error) {
	data, err := os.ReadFile("/proc/sys/kernel/osrelease")
	return strings.TrimSpace(string(data)), err
}
