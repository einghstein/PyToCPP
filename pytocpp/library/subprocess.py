"""subprocess: other programs, their input and what they print.

Not here: preexec_fn, pass_fds, sessions, groups and users.  Text is always UTF-8.
"""
from __future__ import annotations

import os
from typing import Any, Optional

from _process import close, exchange, kill, open_null, pipe, signal_name, spawn, wait

PIPE = -1
STDOUT = -2
DEVNULL = -3
_RUNNING = 1 << 20


class SubprocessError(Exception):
    pass


class CalledProcessError(SubprocessError):
    def __init__(self, returncode: int, cmd: Any, output: Any = None, stderr: Any = None) -> None:
        super().__init__(returncode, cmd, output, stderr)
        self.returncode = returncode
        self.cmd = cmd
        self.output = output
        self.stderr = stderr

    @property
    def stdout(self) -> Any:
        return self.output

    def __str__(self) -> str:
        if self.returncode < 0:
            name = signal_name(-self.returncode)
            if name is None:
                return f"Command '{self.cmd}' died with unknown signal {-self.returncode}."
            return f"Command '{self.cmd}' died with <Signals.{name}: {-self.returncode}>."
        return f"Command '{self.cmd}' returned non-zero exit status {self.returncode}."


class TimeoutExpired(SubprocessError):
    def __init__(self, cmd: Any, timeout: Any, output: Any = None, stderr: Any = None) -> None:
        super().__init__(cmd, timeout, output, stderr)
        self.cmd = cmd
        self.timeout = timeout
        self.output = output
        self.stderr = stderr

    @property
    def stdout(self) -> Any:
        return self.output

    def __str__(self) -> str:
        return f"Command '{self.cmd}' timed out after {self.timeout} seconds"


class CompletedProcess:
    def __init__(self, args: Any, returncode: int, stdout: Any = None, stderr: Any = None) -> None:
        self.args = args
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr

    def __repr__(self) -> str:
        parts = [f"args={self.args!r}", f"returncode={self.returncode!r}"]
        if self.stdout is not None:
            parts.append(f"stdout={self.stdout!r}")
        if self.stderr is not None:
            parts.append(f"stderr={self.stderr!r}")
        return f"CompletedProcess({', '.join(parts)})"

    def check_returncode(self) -> None:
        if self.returncode:
            raise CalledProcessError(self.returncode, self.args, self.stdout, self.stderr)


def _words(args: Any, shell: bool) -> list[str]:
    if isinstance(args, str):
        words = [args]
    elif hasattr(args, "__fspath__"):
        words = [os.fspath(args)]
    else:
        words = [os.fspath(a) for a in args]
    return ["/bin/sh", "-c"] + words if shell else words


class Popen:
    def __init__(self, args: Any, bufsize: int = -1, executable: None = None, stdin: Any = None, stdout: Any = None,
                 stderr: Any = None, shell: bool = False, cwd: Any = None, env: Any = None,
                 universal_newlines: Optional[bool] = None, *, text: Optional[bool] = None,
                 encoding: Optional[str] = None, errors: Optional[str] = None) -> None:
        self.args = args
        self.returncode: Optional[int] = None
        self._text = bool(text or universal_newlines or encoding or errors)
        self._errors = errors or "strict"
        if encoding is not None and encoding.lower().replace("_", "-") not in ("utf-8", "utf8", "ascii"):
            raise NotImplementedError(f"subprocess: text is UTF-8 here, not {encoding}")
        self._pipes = [-1, -1, -1]                            # our ends
        self._files: list[Any] = [None, None, None]
        theirs = [-1, -1, -1]
        ours: list[int] = []                                  # what the child has got by now
        try:
            for i, wanted in enumerate((stdin, stdout, stderr)):
                if wanted is None:
                    continue
                if isinstance(wanted, int):
                    if wanted == PIPE:
                        r, w = pipe()
                        theirs[i], self._pipes[i] = (r, w) if i == 0 else (w, r)
                        ours.append(theirs[i])
                    elif wanted == DEVNULL:
                        theirs[i] = open_null()
                        ours.append(theirs[i])
                    elif wanted == STDOUT and i == 2:
                        theirs[i] = theirs[1] if theirs[1] >= 0 else 1
                    else:
                        theirs[i] = wanted
                else:
                    theirs[i] = wanted.fileno()
            variables: Any = dict(os.environ) if env is None else env
            settings = [f"{os.fspath(k)}={os.fspath(v)}" for k, v in variables.items()]
            words: list[str] = [os.fspath(word) for word in _words(args, shell)]
            self.pid = spawn(words, "" if cwd is None else os.fspath(cwd), settings,
                             theirs[0], theirs[1], theirs[2])
        except BaseException:
            for fd in self._pipes:
                if fd >= 0:
                    close(fd)
            raise
        finally:
            for fd in ours:
                close(fd)

    def _file(self, i: int) -> Any:
        """The stream as a file, made when the program first asks for it."""
        if self._files[i] is None and self._pipes[i] >= 0:
            name = f"/dev/fd/{self._pipes[i]}"
            if self._text:
                file: Any = open(name, "w" if i == 0 else "r", encoding="utf-8", errors=self._errors)
            elif i == 0:
                file = open(name, "wb")
            else:
                file = open(name, "rb")
            self._files[i] = file
            close(self._pipes[i])
            self._pipes[i] = -1
        return self._files[i]

    @property
    def stdin(self) -> Any:
        return self._file(0)

    @property
    def stdout(self) -> Any:
        return self._file(1)

    @property
    def stderr(self) -> Any:
        return self._file(2)

    def _decoded(self, data: bytes) -> Any:
        if not self._text:
            return data
        return data.decode("utf-8", self._errors).replace("\r\n", "\n").replace("\r", "\n")

    def communicate(self, input: Any = None, timeout: Optional[float] = None) -> tuple[Any, Any]:
        data = b""
        if isinstance(input, str):
            data = str(input).encode("utf-8", self._errors)
        elif input is not None:
            data = bytes(input)
        if input is not None and self._pipes[0] < 0 and self._files[0] is None:
            raise ValueError("Cannot send input: stdin is not a pipe")
        if self._files[0] is not None:
            if input is not None:
                self._files[0].write(input)
            self._files[0].close()
        had = [p >= 0 for p in self._pipes]
        results: list[Any] = [f.read() if f is not None else None for f in self._files[1:]]
        out, err, in_time = exchange(self._pipes[0], data, self._pipes[1], self._pipes[2], -1.0 if timeout is None else timeout)
        if not in_time:
            raise TimeoutExpired(self.args, timeout, out if had[1] and out else None, err if had[2] and err else None)
        self._pipes = [-1, -1, -1]
        self.wait(timeout)
        if had[1]:
            results[0] = self._decoded(out)
        if had[2]:
            results[1] = self._decoded(err)
        return results[0], results[1]

    def poll(self) -> Optional[int]:
        if self.returncode is None:
            code = wait(self.pid, 0.0)
            if code != _RUNNING:
                self.returncode = code
        return self.returncode

    def wait(self, timeout: Optional[float] = None) -> int:
        if self.returncode is None:
            code = wait(self.pid, -1.0 if timeout is None else max(timeout, 0.0))
            if code == _RUNNING:
                raise TimeoutExpired(self.args, timeout)
            self.returncode = code
        return self.returncode

    def send_signal(self, sig: int) -> None:
        if self.poll() is None:
            kill(self.pid, sig)

    def terminate(self) -> None:
        self.send_signal(15)

    def kill(self) -> None:
        self.send_signal(9)

    def __enter__(self) -> Popen:
        return self

    def __exit__(self, kind: Any, value: Any, trace: Any) -> None:
        for i, file in enumerate(self._files):
            if file is not None:
                file.close()
            elif self._pipes[i] >= 0:
                close(self._pipes[i])
                self._pipes[i] = -1
        self.wait()

    def __repr__(self) -> str:
        return f"<Popen: returncode: {self.returncode} args: {self.args!r}>"


def run(args: Any, *, stdin: Any = None, input: Any = None, stdout: Any = None, stderr: Any = None,
        capture_output: bool = False, shell: bool = False, cwd: Any = None, timeout: Optional[float] = None,
        check: bool = False, encoding: Optional[str] = None, errors: Optional[str] = None,
        text: Optional[bool] = None, env: Any = None, universal_newlines: Optional[bool] = None) -> CompletedProcess:
    if input is not None:
        if stdin is not None:
            raise ValueError("stdin and input arguments may not both be used.")
        stdin = PIPE
    if capture_output:
        if stdout is not None or stderr is not None:
            raise ValueError("stdout and stderr arguments may not be used with capture_output.")
        stdout = stderr = PIPE
    process = Popen(args, stdin=stdin, stdout=stdout, stderr=stderr, shell=shell, cwd=cwd, env=env,
                    universal_newlines=universal_newlines, text=text, encoding=encoding, errors=errors)
    try:
        out, err = process.communicate(input, timeout)
    except BaseException:
        process.kill()
        process.wait()
        raise
    code = process.wait()
    if check and code:
        raise CalledProcessError(code, args, out, err)
    return CompletedProcess(args, code, out, err)


def call(args: Any, *, stdin: Any = None, stdout: Any = None, stderr: Any = None, shell: bool = False,
         cwd: Any = None, timeout: Optional[float] = None, env: Any = None) -> int:
    process = Popen(args, stdin=stdin, stdout=stdout, stderr=stderr, shell=shell, cwd=cwd, env=env)
    try:
        return process.wait(timeout)
    except BaseException:
        process.kill()
        process.wait()
        raise


def check_call(args: Any, *, stdin: Any = None, stdout: Any = None, stderr: Any = None, shell: bool = False,
               cwd: Any = None, timeout: Optional[float] = None, env: Any = None) -> int:
    code = call(args, stdin=stdin, stdout=stdout, stderr=stderr, shell=shell, cwd=cwd, timeout=timeout, env=env)
    if code:
        raise CalledProcessError(code, args)
    return 0


def check_output(args: Any, *, stdin: Any = None, input: Any = None, stderr: Any = None, shell: bool = False,
                 cwd: Any = None, timeout: Optional[float] = None, encoding: Optional[str] = None,
                 errors: Optional[str] = None, text: Optional[bool] = None, env: Any = None,
                 universal_newlines: Optional[bool] = None) -> Any:
    return run(args, stdin=stdin, input=input, stdout=PIPE, stderr=stderr, shell=shell, cwd=cwd, timeout=timeout,
               check=True, encoding=encoding, errors=errors, text=text, env=env,
               universal_newlines=universal_newlines).stdout


def getstatusoutput(cmd: Any) -> tuple[int, str]:
    done = run(cmd, shell=True, text=True, stdout=PIPE, stderr=STDOUT)
    text: str = done.stdout
    return done.returncode, text.removesuffix("\n")


def getoutput(cmd: Any) -> str:
    return getstatusoutput(cmd)[1]
