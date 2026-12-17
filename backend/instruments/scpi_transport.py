"""One synchronous stream, owned exclusively by the instrument worker."""
import socket


def read_block(read, limit=8_000_000):
    prefix = read(2)
    if len(prefix) != 2 or prefix[:1] != b"#" or not 49 <= prefix[1] <= 57:
        raise ConnectionError("Invalid definite-length SCPI block")
    digits = read(prefix[1] - 48)
    if not digits.isdigit() or len(digits) != prefix[1] - 48:
        raise ConnectionError("Invalid SCPI length")
    size = int(digits)
    if not 0 < size <= limit:
        raise ConnectionError(f"Unexpected SCPI payload size {size}")
    data = read(size)
    if len(data) != size:
        raise ConnectionError("Truncated SCPI payload")
    return data


class Transport:
    sock = reader = None

    def __init__(self, address, timeout, log):
        self.address, self.timeout, self.log = address, timeout, log

    def open(self):
        self.sock = socket.create_connection(self.address, timeout=self.timeout)
        self.reader = self.sock.makefile("rb")

    def close(self):
        if self.reader:
            self.reader.close()
        if self.sock:
            self.sock.close()
        self.sock = self.reader = None

    def write(self, command):
        self.log(command)
        self.sock.sendall((command + "\n").encode("ascii"))

    def query(self, command):
        self.write(command)
        line = self.reader.readline(4096)
        if not line.endswith(b"\n"):
            raise ConnectionError("Incomplete SCPI response")
        return line.decode("ascii").strip()

    def block(self, command):
        self.write(command)
        data = read_block(self.reader.read)
        if self.reader.readline(3) not in (b"\n", b"\r\n"):
            raise ConnectionError("Missing SCPI block terminator")
        return data
