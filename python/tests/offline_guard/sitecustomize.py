"""Test/build harness only. Never included in the installed runtime package."""
import sys

def deny_network(event, args):
    if event.startswith('socket.') and event not in ('socket.gethostname',):
        raise PermissionError('OFFLINE_HARNESS_NETWORK_DENIED')

sys.addaudithook(deny_network)
