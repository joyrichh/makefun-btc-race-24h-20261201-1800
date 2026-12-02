"""Give local Node children ordinary pipes rather than Node's socket stdio."""

import subprocess
import sys
import threading


def forward(source, destination):
    try:
        for line in source:
            destination.write(line)
            destination.flush()
    except (BrokenPipeError, ValueError):
        pass


def main():
    child = subprocess.Popen(sys.argv[1:], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    incoming = threading.Thread(target=forward, args=(sys.stdin.buffer, child.stdin), daemon=True)
    outgoing = threading.Thread(target=forward, args=(child.stdout, sys.stdout.buffer))
    errors = threading.Thread(target=forward, args=(child.stderr, sys.stderr.buffer))
    for worker in (incoming, outgoing, errors):
        worker.start()
    status = child.wait()
    outgoing.join()
    errors.join()
    raise SystemExit(status)


if __name__ == "__main__":
    main()
