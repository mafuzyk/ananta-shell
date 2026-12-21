"""Small ext-workspace-v1 client. labwc has one desktop group across outputs.

Keep handles on the connection that received them. Only bind the registry and
workspace manager: neither interface passes file descriptors to this client.
"""
import json
import select
import socket
import struct
import sys


def uint(data):
    return struct.unpack_from('=I', data)[0]


def string(data):
    size = uint(data)
    if not 1 <= size <= len(data) - 4 or data[size + 3] != 0:
        raise ValueError('invalid-string')
    return data[4:3 + size].decode()


def send(sock, obj, opcode, body=b''):
    sock.sendall(struct.pack('=II', obj, ((len(body) + 8) << 16) | opcode) + body)


def receive(sock, size):
    data = sock.recv(size, socket.MSG_WAITALL)
    if len(data) != size:
        raise EOFError('display-closed')
    return data


def watch(sock):
    interface = b'ext_workspace_manager_v1\0'
    spaces = {}
    active = set()
    serial = 0
    send(sock, 1, 1, struct.pack('=I', 2))  # wl_display.get_registry
    while True:
        readable, _, _ = select.select([sock, sys.stdin], [], [])
        if sock in readable:
            obj, word = struct.unpack('=II', receive(sock, 8))
            size, event = word >> 16, word & 0xffff
            if size < 8 or size % 4:
                raise ValueError('bad-frame')
            body = receive(sock, size - 8) if size > 8 else b''
            if obj == 1 and event == 0:
                return
            if obj == 2 and event == 0 and string(body[4:]) == 'ext_workspace_manager_v1':
                send(sock, 2, 0, body[:4] + struct.pack('=I', len(interface)) +
                     interface.ljust((len(interface) + 3) & ~3, b'\0') + struct.pack('=II', 1, 3))
            elif obj == 3:
                if event == 1:  # workspace
                    serial += 1
                    spaces[uint(body)] = dict(selector=serial, name=str(serial), active=False)
                elif event == 2:  # done: all related events form one batch
                    print(json.dumps(dict(available=True, spaces=[row for key, row in spaces.items()
                                                                if key in active])), flush=True)
                elif event == 3:
                    return
            elif obj in spaces:
                row = spaces[obj]
                if event == 1:
                    row['name'] = string(body)
                elif event == 3:
                    state = uint(body)
                    row.update(active=bool(state & 1), focused=bool(state & 1), urgent=bool(state & 2))
                elif event == 4:
                    if uint(body) & 1:
                        active.add(obj)
                    else:
                        active.discard(obj)
                elif event == 5:
                    spaces.pop(obj)
                    active.discard(obj)
                    send(sock, obj, 0)
        if sys.stdin in readable:
            line = sys.stdin.readline(128)
            if not line:
                return
            selector = json.loads(line)
            for key, row in spaces.items():
                if key in active and type(selector) is int and row['selector'] == selector:
                    send(sock, key, 1)  # activate
                    send(sock, 3, 0)  # commit
                    break
