"""Plugs a virtual Ampere Hunter into this Linux computer, with the USB identity of the real one.

The kernel sees a USB serial port, /dev/ttyACM0. Behind it is the simulated device of the Python library. This needs
root and the kernel module vhci-hcd, which belongs to USB/IP. The device disappears when the program ends.
"""

import socket
import struct
import threading
import time
from collections import deque
from pathlib import Path

from amperehunter.device import PRODUCT, USB_IDS
from amperehunter.simulated import SimulatedPort

ATTACH = Path("/sys/devices/platform/vhci_hcd.0/attach")
HIGH_SPEED = 3
SUBMIT, UNLINK, SUBMITTED, UNLINKED = 1, 2, 3, 4
STALL, RESET = -32, -104
BULK_IN, INTERRUPT_IN = 1, 3

VENDOR, NUMBER = next(iter(USB_IDS))
DEVICE = struct.pack("<BBHBBBBHHHBBBB", 18, 1, 0x200, 2, 0, 0, 64, VENDOR, NUMBER, 0x100, 1, 2, 3, 1)
FUNCTIONS = bytes([5, 0x24, 0, 0x10, 1, 5, 0x24, 1, 0, 1, 4, 0x24, 2, 2, 5, 0x24, 6, 0, 1])
INTERFACES = (
    bytes([9, 4, 0, 0, 1, 2, 2, 0, 0]) + FUNCTIONS
    + struct.pack("<BBBBHB", 7, 5, 0x80 | INTERRUPT_IN, 3, 16, 9)
    + bytes([9, 4, 1, 0, 2, 10, 0, 0, 0])
    + struct.pack("<BBBBHB", 7, 5, 0x80 | BULK_IN, 2, 512, 0)
    + struct.pack("<BBBBHB", 7, 5, 2, 2, 512, 0)
)  # fmt: skip
CONFIGURATION = struct.pack("<BBHBBBBB", 9, 2, 9 + len(INTERFACES), 2, 1, 0, 0x80, 50) + INTERFACES
STRINGS = ["", "Ampere Hunter project", PRODUCT, "virtual"]


class Device:
    """Answers the requests of the kernel."""

    def __init__(self, connection: socket.socket) -> None:
        self.connection = connection
        self.port = SimulatedPort(timeout=0)
        self.lock = threading.Lock()
        self.waiting: deque[tuple[int, int]] = deque()  # reads of the serial data: number and size
        self.coding = struct.pack("<IBBB", 115200, 0, 0, 8)

    def receive(self, size: int) -> bytes:
        data = b""
        while len(data) < size:
            part = self.connection.recv(size - len(data))
            if not part:
                raise EOFError
            data += part
        return data

    def answer(self, number: int, status: int = 0, data: bytes = b"", length: int | None = None) -> None:
        size = len(data) if length is None else length
        self.connection.sendall(struct.pack(">5I5i8x", SUBMITTED, number, 0, 0, 0, status, size, 0, 0, 0) + data)

    def run(self) -> None:
        threading.Thread(target=self.send_data, daemon=True).start()
        while True:
            command, number, _, is_in, endpoint = struct.unpack(">5I", self.receive(20))
            rest = self.receive(28)
            if command == UNLINK:
                self.unlink(number, struct.unpack_from(">I", rest)[0])
                continue
            size = struct.unpack_from(">I", rest, 4)[0]
            data = b"" if is_in else self.receive(size)
            with self.lock:
                if endpoint == 0:
                    self.control(number, rest[20:28], data)
                elif not is_in:
                    self.port.write(data)
                    self.answer(number, length=size)
                elif endpoint == BULK_IN:
                    self.waiting.append((number, size))
                # The interrupt endpoint never has anything to say

    def unlink(self, number: int, other: int) -> None:
        with self.lock:
            self.waiting = deque(w for w in self.waiting if w[0] != other)
            self.connection.sendall(struct.pack(">5Ii24x", UNLINKED, number, 0, 0, 0, RESET))

    def control(self, number: int, setup: bytes, data: bytes) -> None:
        kind, request, value, _, size = struct.unpack("<BBHHH", setup)
        if kind == 0x80 and request == 6:  # get descriptor
            index = value & 0xFF
            found = {1: DEVICE, 2: CONFIGURATION}.get(value >> 8)
            if value >> 8 == 3 and index < len(STRINGS):
                text = STRINGS[index].encode("utf-16-le") if index else b"\x09\x04"
                found = bytes([len(text) + 2, 3]) + text
            self.answer(number, 0 if found else STALL, (found or b"")[:size])
        elif kind & 0x80 and request == 0:  # get status
            self.answer(number, data=b"\0\0"[:size])
        elif kind == 0xA1 and request == 0x21:
            self.answer(number, data=self.coding[:size])
        elif kind & 0x80:
            self.answer(number, STALL)
        else:
            if kind == 0x21 and request == 0x20:
                self.coding = data
            if kind == 0x21 and request == 0x22 and not value & 1:  # the program closed the port
                self.port.write(b"\nstop\noutput off\n")
                self.port.read(1 << 30)
            self.answer(number, length=size)

    def send_data(self) -> None:
        while True:
            with self.lock:
                while self.waiting and (data := self.port.read(min(self.waiting[0][1], self.port.in_waiting))):
                    self.answer(self.waiting.popleft()[0], data=data)
            time.sleep(0.001)


def main() -> None:
    """Plug in, and stay until the program is stopped."""
    ours, kernel = socket.socketpair()
    device = Device(ours)
    thread = threading.Thread(target=device.run, daemon=True)
    thread.start()
    ATTACH.write_text(f"0 {kernel.fileno()} 65537 {HIGH_SPEED}")
    kernel.close()
    print("plugged in", flush=True)
    thread.join()


if __name__ == "__main__":
    main()
