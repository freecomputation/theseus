"""Preconnect the two server UARTs. There is no relay program on this link."""
import socket


def console(root, stack, cmd, fds):
    source, sink = (stack.enter_context(s) for s in socket.socketpair())
    # An early printk burst can otherwise fill a Unix socket with many
    # single-byte writes. Neither endpoint remains open in the parent.
    source.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,4<<20)
    fds.extend([source.fileno(),sink.fileno()])
    cmd.extend(["-chardev", f"socket,id=console,fd={source.fileno()},logfile={root/'linux.log'}",
                "-serial", "chardev:console",
                "-chardev", f"socket,id=listen,fd={sink.fileno()}",
                "-device", "isa-serial,index=2,chardev=listen"])
    return source, sink
