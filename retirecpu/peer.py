"""Independent Linux witness and offline replay for a single CPU handoff."""
from bridge.peer import Peer as BridgePeer
from bridge.wire_verify import verify_stream as verify_reports


class Peer(BridgePeer):
    def __init__(self, stack, root):
        super().__init__(stack, root, mode="retirecpu")


def verify_stream(peer, states):
    """Return both UART records, the final checkpoint + digest, port and gap list."""
    return verify_reports(peer, states, mode="retirecpu")
