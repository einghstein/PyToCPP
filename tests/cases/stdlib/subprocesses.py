"""subprocess: other programs, their input, output, exit codes and time limits."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from subprocess import DEVNULL, PIPE, STDOUT, CalledProcessError, TimeoutExpired

done = subprocess.run(["echo", "hello", "two words"], capture_output=True, text=True)
print(done, done.returncode, repr(done.stdout), repr(done.stderr))
print(subprocess.run(["cat"], input=b"bytes\x00\xff", stdout=PIPE).stdout)
print(subprocess.run(["tr", "a-z", "A-Z"], input="text é\n", capture_output=True, encoding="utf-8").stdout, end="")
print(subprocess.run("echo $((6 * 7)); echo problem >&2; exit 3", shell=True, capture_output=True, text=True))
print(subprocess.run(["sh", "-c", "echo out; echo err >&2"], stdout=PIPE, stderr=STDOUT, text=True).stdout)
print(subprocess.run(["true"]), subprocess.call("exit 4", shell=True), subprocess.check_call(["true"]))
print(subprocess.check_output(["printf", "a\\r\\nb"], text=True).splitlines(), subprocess.getoutput("echo hi; echo there"))
print(subprocess.getstatusoutput("echo x; exit 2"))

for action in ("status", "missing", "folder", "signal", "output", "denied", "both", "stdin"):
    try:
        if action == "status":
            subprocess.run(["false"], check=True)
        elif action == "missing":
            subprocess.run(["no-such-program-here", "x"])
        elif action == "folder":
            subprocess.run(["true"], cwd="/no/such/folder")
        elif action == "signal":
            subprocess.run("kill -9 $$", shell=True, check=True)
        elif action == "output":
            subprocess.check_output("echo partly; exit 7", shell=True)
        elif action == "denied":
            subprocess.run(["/etc/passwd"])
        elif action == "both":
            subprocess.run(["true"], capture_output=True, stdout=PIPE)
        else:
            subprocess.run(["true"], input="x", stdin=PIPE)
    except CalledProcessError as e:
        print(action, e, e.returncode, e.cmd, e.output, e.stderr)
    except OSError as e:
        print(action, type(e).__name__, e, e.errno, e.filename)
    except ValueError as e:
        print(action, "ValueError", e)

try:
    subprocess.run(["sleep", "5"], timeout=0.05)
except TimeoutExpired as e:
    print(e.cmd, e.timeout)
try:
    subprocess.run("echo early; exec sleep 5", shell=True, capture_output=True, timeout=0.3)
except subprocess.SubprocessError as e:
    print(type(e).__name__, isinstance(e, TimeoutExpired) and e.stdout)

with tempfile.TemporaryDirectory() as root:
    print(subprocess.run(["pwd", "-P"], cwd=root, capture_output=True, text=True).stdout.strip() == os.path.realpath(root))
    script = Path(root) / "tool.sh"
    script.write_text("#!/bin/sh\necho \"tool got $# $1\"\nread line\necho \"line=$line\"\necho $NAME\n")
    script.chmod(0o755)
    print(subprocess.run([script, "arg"], input="first\nsecond\n", capture_output=True, text=True,
                         env={"NAME": "value", "PATH": os.environ["PATH"]}).stdout)
    log = os.path.join(root, "log.txt")
    with open(log, "w") as f:
        f.write("before\n")
        subprocess.run(["echo", "from the program"], stdout=f, stderr=DEVNULL)
    with open(log) as f:
        print(subprocess.run(["wc", "-l"], stdin=f, capture_output=True, text=True).stdout.strip())
    print(open(log).read(), end="")

# more than a pipe holds, both ways
big = "0123456789abcde\n" * 40000
print(subprocess.run(["cat"], input=big, capture_output=True, text=True).stdout == big)
print(len(subprocess.run(["head", "-c", "5"], input=big, capture_output=True, text=True).stdout))

with subprocess.Popen(["sort", "-n"], stdin=PIPE, stdout=PIPE, text=True) as sorter:
    for n in (30, 4, 100, 1):
        print(n, file=sorter.stdin)
    sorter.stdin.close()
    print([int(line) for line in sorter.stdout])
print(sorter.returncode)
p = subprocess.Popen("read x; echo got $x; exit 5", shell=True, stdin=PIPE, stdout=PIPE, stderr=PIPE, text=True)
print(p.poll(), p.communicate("word\n"), p.returncode, p.poll(), p.pid > 1)
p = subprocess.Popen(["sleep", "10"])
try:
    p.wait(0.02)
except TimeoutExpired as e:
    print(e)
p.terminate()
print(p.wait(), p)
p = subprocess.Popen(["sleep", "10"], stdout=DEVNULL)
p.kill()
print(p.wait(), p.returncode)
one = subprocess.Popen(["printf", "b\\na\\nc\\n"], stdout=PIPE)
two = subprocess.Popen(["sort"], stdin=one.stdout, stdout=PIPE)
one.stdout.close()
print(two.communicate()[0], one.wait())
print("order 1")
sys.stdout.flush()
subprocess.run(["echo", "order 2"])
print("order 3")
