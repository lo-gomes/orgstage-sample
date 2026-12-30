"""Starts, checks and stops the service of this folder: python3 scripts/service.py start|smoke|stop

The running service holds a lock on build/service.lock, and the file holds its number. So a number left behind by a
service that has ended, or copied from another folder, is never used."""
import contextlib
import fcntl
import http.client
import json
import os
import pathlib
import signal
import subprocess
import sys
import time

EXPECTED = {"message": "hello from the sample service"}
LOCK, LOG = pathlib.Path("build/service.lock"), pathlib.Path("build/service.log")


def get():
    """The direct answer to GET /: no proxy, no redirect."""
    connection = http.client.HTTPConnection("127.0.0.1", 8080, timeout=5)
    try:
        connection.request("GET", "/")
        answer = connection.getresponse()
        return answer.status, answer.read()
    finally:
        connection.close()


def stop():
    """Ends the service if it runs. Returns the lock file, locked."""
    LOCK.parent.mkdir(exist_ok=True)
    lock = LOCK.open("a+")
    for n in range(100):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return lock
        except BlockingIOError:
            lock.seek(0)
            number = lock.read()
        if number and n in (0, 50):
            with contextlib.suppress(ProcessLookupError):  # it has just ended by itself
                os.kill(int(number), signal.SIGTERM if n == 0 else signal.SIGKILL)
        time.sleep(0.1)
    sys.exit("the service does not stop")


def answers():
    try:
        return "listening on" in LOG.read_text() and get()[0] == 200
    except (OSError, http.client.HTTPException):
        return False


def start():
    lock = stop()
    lock.truncate(0)
    with LOG.open("wb") as log:
        how = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "start_new_session": True}
        p = subprocess.Popen([sys.executable, "-m", "service"], pass_fds=[lock.fileno()], **how)
    lock.write(str(p.pid))
    lock.flush()
    for _ in range(100):
        ready = answers()
        if p.poll() is not None:
            break
        if ready:
            return
        time.sleep(0.1)
    p.kill()
    p.wait()
    sys.exit("the service did not start:\n" + LOG.read_text())


def smoke():
    try:
        status, body = get()
        right = status == 200 and json.loads(body) == EXPECTED
    except (OSError, ValueError, http.client.HTTPException) as e:
        sys.exit(f"smoke: {e!r}")
    if not right:
        sys.exit(f"smoke: unexpected answer {status} {body[:200]!r}")
    print("smoke: the service answers")


{"start": start, "smoke": smoke, "stop": stop}[sys.argv[1]]()
