//go:build relay

package main

import "syscall"

func reboot() error {
	_, _, e := syscall.Syscall(syscall.SYS_REBOOT, 0, 0, 0)
	return e
}
