#!/usr/bin/env python3
"""Tiny QEMU human-monitor client over a unix socket.
Usage: qmon.py <socket> <command...>
Example: qmon.py /tmp/x16mon.sock screendump /tmp/shot.ppm
"""
import socket, sys, time

sock_path = sys.argv[1]
cmd = ' '.join(sys.argv[2:])

s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(sock_path)
time.sleep(0.2)
# drain banner
s.setblocking(False)
try:
    while True:
        if not s.recv(4096):
            break
except BlockingIOError:
    pass
s.setblocking(True)

s.sendall((cmd + '\n').encode())
time.sleep(0.4)
s.setblocking(False)
out = b''
try:
    while True:
        chunk = s.recv(4096)
        if not chunk:
            break
        out += chunk
except BlockingIOError:
    pass
print(out.decode(errors='replace'))
s.close()
