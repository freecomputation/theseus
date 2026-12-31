package wire

import "syscall"

const device = "/dev/dty00"
const setTermios = syscall.TIOCSETA
const baudFlags = 0
