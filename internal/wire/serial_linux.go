package wire

import "syscall"

const device = "/dev/ttyS1"
const setTermios = syscall.TCSETS
const baudFlags = syscall.B115200
