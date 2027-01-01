"""asyncio: the event loop, tasks, locks, queues and timeouts, after CPython's.

Not here: everything that waits for files, sockets, processes or threads (streams, subprocesses, run_in_executor(), to_thread()),
debug mode, and the message about exceptions nobody asked for.
"""
from __future__ import annotations

import heapq
import time as _time
from _async_tools import set_hooks
from _exception_groups import ExceptionGroup
from collections import deque
from typing import Any, Optional

FIRST_COMPLETED = "FIRST_COMPLETED"
FIRST_EXCEPTION = "FIRST_EXCEPTION"
ALL_COMPLETED = "ALL_COMPLETED"


class CancelledError(BaseException):
    """The Future or Task was cancelled."""


class InvalidStateError(Exception):
    """The operation is not allowed in this state."""


class QueueEmpty(Exception):
    pass


class QueueFull(Exception):
    pass


class QueueShutDown(Exception):
    pass


class BrokenBarrierError(RuntimeError):
    pass



# ---- The loop --------------------------------------------------------------
class Handle:
    def __init__(self, callback: Any, args: Any, when: float = 0.0) -> None:
        self._callback = callback
        self._args = args
        self._when = when
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def cancelled(self) -> bool:
        return self._cancelled

    def when(self) -> float:
        return self._when

    def _run(self) -> None:
        if not self._cancelled:
            self._callback(*self._args)


TimerHandle = Handle


class AbstractEventLoop:
    def __init__(self) -> None:
        self._ready: deque[Handle] = deque()
        self._timers: list[tuple[float, int, Handle]] = []
        self._count = 0
        self._closed = False
        self._running = False
        self._stopping = False
        self._current: Optional[Task] = None
        self._tasks: list[Task] = []
        self._names = 0

    def time(self) -> float:
        return _time.monotonic()

    def call_soon(self, callback: Any, *args: Any) -> Handle:
        if self._closed:
            raise RuntimeError("Event loop is closed")
        handle = Handle(callback, args)
        self._ready.append(handle)
        return handle

    def call_later(self, delay: float, callback: Any, *args: Any) -> Handle:
        return self.call_at(self.time() + delay, callback, *args)

    def call_at(self, when: float, callback: Any, *args: Any) -> Handle:
        handle = Handle(callback, args, when)
        self._count += 1
        heapq.heappush(self._timers, (when, self._count, handle))
        return handle

    def create_future(self) -> Future:
        return Future()

    def create_task(self, coro: Any, *, name: Any = None) -> Task:
        return Task(coro, self, name)

    def _run_once(self) -> None:
        while self._timers and self._timers[0][2]._cancelled:
            heapq.heappop(self._timers)
        if not self._ready and not self._stopping:
            if self._timers:
                wait = self._timers[0][0] - self.time()
                if wait > 0:
                    _time.sleep(wait)
            else:
                _time.sleep(3600.0)                           # CPython waits for ever, too
        now = self.time() + 1e-9
        while self._timers and self._timers[0][0] < now:
            self._ready.append(heapq.heappop(self._timers)[2])
        for _ in range(len(self._ready)):
            self._ready.popleft()._run()

    def run_forever(self) -> None:
        global _running
        if self._closed:
            raise RuntimeError("Event loop is closed")
        if self._running:
            raise RuntimeError("This event loop is already running")
        if _running is not None:
            raise RuntimeError("Cannot run the event loop while another loop is running")
        self._running = True
        _running = self
        try:
            while True:
                self._run_once()
                if self._stopping:
                    break
        finally:
            self._stopping = False
            self._running = False
            _running = None

    def _stop_when_done(self, future: Any) -> None:
        self._stopping = True

    def run_until_complete(self, future: Any) -> Any:
        if self._closed:
            raise RuntimeError("Event loop is closed")
        task = future if isinstance(future, Future) else Task(future, self, None)
        task.add_done_callback(self._stop_when_done)
        self.run_forever()
        task.remove_done_callback(self._stop_when_done)
        if not task.done():
            raise RuntimeError("Event loop stopped before Future completed.")
        return task.result()

    def stop(self) -> None:
        self._stopping = True

    def is_running(self) -> bool:
        return self._running

    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        if self._running:
            raise RuntimeError("Cannot close a running event loop")
        self._closed = True
        self._ready.clear()
        self._timers.clear()

    def get_debug(self) -> bool:
        return False

    def set_debug(self, enabled: bool) -> None:
        pass


_running: Optional[AbstractEventLoop] = None
_set: Optional[AbstractEventLoop] = None


def new_event_loop() -> AbstractEventLoop:
    return AbstractEventLoop()


def set_event_loop(loop: Optional[AbstractEventLoop]) -> None:
    global _set
    _set = loop


def get_running_loop() -> AbstractEventLoop:
    if _running is None:
        raise RuntimeError("no running event loop")
    return _running


def get_event_loop() -> AbstractEventLoop:
    global _set
    if _running is not None:
        return _running
    if _set is None:
        _set = AbstractEventLoop()
    return _set


# ---- Futures and tasks -----------------------------------------------------
class Future:
    def __init__(self) -> None:
        self._state = "PENDING"
        self._result: Any = None
        self._exception: Any = None
        self._callbacks: list[Any] = []
        self._cancel_message: Any = None
        self._loop = get_event_loop()

    def get_loop(self) -> AbstractEventLoop:
        return self._loop

    def done(self) -> bool:
        return self._state != "PENDING"

    def cancelled(self) -> bool:
        return self._state == "CANCELLED"

    def _cancelled_error(self) -> CancelledError:
        return CancelledError() if self._cancel_message is None else CancelledError(self._cancel_message)

    def result(self) -> Any:
        if self._state == "CANCELLED":
            raise self._cancelled_error()
        if self._state == "PENDING":
            raise InvalidStateError("Result is not set.")
        if self._exception is not None:
            raise self._exception
        return self._result

    def exception(self) -> Any:
        if self._state == "CANCELLED":
            raise self._cancelled_error()
        if self._state == "PENDING":
            raise InvalidStateError("Exception is not set.")
        return self._exception

    def _finish(self, state: str) -> None:
        self._state = state
        callbacks = self._callbacks
        self._callbacks = []
        for callback in callbacks:
            self._loop.call_soon(callback, self)

    def set_result(self, result: Any) -> None:
        if self._state != "PENDING":
            raise InvalidStateError("invalid state")
        self._result = result
        self._finish("FINISHED")

    def set_exception(self, exception: Any) -> None:
        if self._state != "PENDING":
            raise InvalidStateError("invalid state")
        self._exception = exception
        self._finish("FINISHED")

    def cancel(self, msg: Any = None) -> bool:
        if self._state != "PENDING":
            return False
        self._cancel_message = msg
        self._finish("CANCELLED")
        return True

    def add_done_callback(self, callback: Any) -> None:
        if self._state != "PENDING":
            self._loop.call_soon(callback, self)
        else:
            self._callbacks.append(callback)

    def remove_done_callback(self, callback: Any) -> int:
        kept = [c for c in self._callbacks if c != callback]
        removed = len(self._callbacks) - len(kept)
        self._callbacks = kept
        return removed

    def __iter__(self) -> Any:
        if self._state == "PENDING":
            yield self
        if self._state == "PENDING":
            raise RuntimeError("await wasn't used with future")
        return self.result()


class Task(Future):
    def __init__(self, coro: Any, loop: AbstractEventLoop, name: Any) -> None:
        super().__init__()
        self._loop = loop
        loop._names += 1
        self._name = f"Task-{loop._names}" if name is None else str(name)
        self._coro = coro
        self._waits_for: Optional[Future] = None
        self._must_cancel = False
        self._requests = 0
        loop._tasks.append(self)
        loop.call_soon(self._step)

    def get_name(self) -> str:
        return self._name

    def set_name(self, name: Any) -> None:
        self._name = str(name)

    def get_coro(self) -> Any:
        return self._coro

    def cancel(self, msg: Any = None) -> bool:
        if self._state != "PENDING":
            return False
        self._requests += 1
        if self._waits_for is not None and self._waits_for.cancel(msg):
            return True
        self._must_cancel = True
        self._cancel_message = msg
        return True

    def cancelling(self) -> int:
        return self._requests

    def uncancel(self) -> int:
        if self._requests > 0:
            self._requests -= 1
            if self._requests == 0:
                self._must_cancel = False
        return self._requests

    def _leave(self) -> None:
        self._loop._tasks.remove(self)

    def _step(self, error: Any = None) -> None:
        if self._must_cancel:
            if not isinstance(error, CancelledError):
                error = self._cancelled_error()
            self._must_cancel = False
        self._waits_for = None
        loop = self._loop
        before = loop._current
        loop._current = self
        try:
            got = self._coro.send(None) if error is None else self._coro.throw(error)
        except StopIteration as e:
            if self._must_cancel:
                self._must_cancel = False
                super().cancel(self._cancel_message)
            else:
                super().set_result(e.value)
            self._leave()
        except CancelledError as e:
            self._cancel_message = e.args[0] if e.args else None
            super().cancel(self._cancel_message)
            self._leave()
        except (KeyboardInterrupt, SystemExit) as e:
            super().set_exception(e)
            self._leave()
            raise
        except BaseException as e:
            super().set_exception(e)
            self._leave()
        else:
            if got is None:
                loop.call_soon(self._step)
            elif isinstance(got, Future):
                if got is self:
                    loop.call_soon(self._step, RuntimeError("Task cannot await on itself"))
                else:
                    got.add_done_callback(self._wake_up)
                    self._waits_for = got
                    if self._must_cancel and got.cancel(self._cancel_message):
                        self._must_cancel = False
            else:
                loop.call_soon(self._step, RuntimeError(f"Task got bad yield: {got!r}"))
        finally:
            loop._current = before

    def _wake_up(self, future: Any) -> None:
        if future.cancelled():
            self._step(future._cancelled_error())
        else:
            self._step(future.exception())


def ensure_future(what: Any, *, loop: Optional[AbstractEventLoop] = None) -> Future:
    if isinstance(what, Future):
        return what
    return Task(what, loop if loop is not None else get_event_loop(), None)


def create_task(coro: Any, *, name: Any = None) -> Task:
    return Task(coro, get_running_loop(), name)


def current_task(loop: Optional[AbstractEventLoop] = None) -> Optional[Task]:
    return (loop if loop is not None else get_running_loop())._current


def all_tasks(loop: Optional[AbstractEventLoop] = None) -> set[Task]:
    return set((loop if loop is not None else get_running_loop())._tasks)


def isfuture(what: Any) -> bool:
    return isinstance(what, Future)


# ---- Running ---------------------------------------------------------------
class Runner:
    def __init__(self, *, debug: Any = None) -> None:
        self._loop = AbstractEventLoop()

    def __enter__(self) -> Runner:
        return self

    def __exit__(self, kind: Any, value: Any, trace: Any) -> None:
        self.close()

    def get_loop(self) -> AbstractEventLoop:
        return self._loop

    def run(self, coro: Any) -> Any:
        if _running is not None:
            raise RuntimeError("Runner.run() cannot be called from a running event loop")
        return self._loop.run_until_complete(coro)

    def close(self) -> None:
        if self._loop._closed:
            return
        left = list(self._loop._tasks)
        if left:
            for task in left:
                task.cancel()
            self._loop.run_until_complete(_finish_all(left))
        bodies = [b for b in _generators if b.started and not b.ended]
        _generators.clear()
        if bodies:
            self._loop.run_until_complete(_close_all(bodies))
        self._loop.close()


_generators: list[Any] = []                       # async generators somebody has begun to read


def _generator_started(body: Any) -> None:
    if len(_generators) > 100:
        _generators[:] = [b for b in _generators if not b.ended]
    _generators.append(body)


def _generator_abandoned(body: Any) -> None:
    if _running is not None:
        _running.call_soon(_running.create_task, body.aclose())


set_hooks(_generator_started, _generator_abandoned)


async def _close_all(bodies: list[Any]) -> None:
    for body in bodies:
        await body.aclose()


async def _finish_all(tasks: list[Task]) -> None:
    for task in tasks:
        try:
            await task
        except BaseException:
            pass


def run(main: Any, *, debug: Any = None) -> Any:
    if _running is not None:
        raise RuntimeError("asyncio.run() cannot be called from a running event loop")
    with Runner() as runner:
        return runner.run(main)


# ---- Waiting ---------------------------------------------------------------
def _pass_control() -> Any:
    yield


def _set_unless_cancelled(future: Any, result: Any) -> None:
    if not future.done():
        future.set_result(result)


async def sleep(delay: float, result: Any = None) -> Any:
    if delay <= 0:
        await _pass_control()
        return result
    loop = get_running_loop()
    future = Future()
    handle = loop.call_later(delay, _set_unless_cancelled, future, result)
    try:
        return await future
    finally:
        handle.cancel()


class _Gathering(Future):
    def __init__(self, children: list[Any], return_exceptions: bool) -> None:
        super().__init__()
        self._children = children
        self._return_exceptions = return_exceptions
        self._left = 0
        self._asked = False
        seen: list[Any] = []
        for child in children:
            if not any(child is s for s in seen):
                seen.append(child)
        self._left = len(seen)
        for child in seen:
            child.add_done_callback(self._one_done)

    def cancel(self, msg: Any = None) -> bool:
        if self.done():
            return False
        any_ = False
        for child in self._children:
            if child.cancel(msg):
                any_ = True
        if any_:
            self._asked = True
            self._cancel_message = msg
        return any_

    def _one_done(self, future: Any) -> None:
        self._left -= 1
        if self.done():
            return
        if not self._return_exceptions:
            if future.cancelled():
                self.set_exception(future._cancelled_error())
                return
            if future.exception() is not None:
                self.set_exception(future.exception())
                return
        if self._left == 0:
            results: list[Any] = []
            for child in self._children:
                if child.cancelled():
                    results.append(CancelledError("" if child._cancel_message is None else child._cancel_message))
                elif child.exception() is not None:
                    results.append(child.exception())
                else:
                    results.append(child.result())
            if self._asked:
                self.set_exception(self._cancelled_error())
            else:
                self.set_result(results)


def gather(*coros_or_futures: Any, return_exceptions: bool = False) -> Future:
    if not coros_or_futures:
        empty = Future()
        empty.set_result([])
        return empty
    return _Gathering([ensure_future(c) for c in coros_or_futures], return_exceptions)


class _Shield(Future):
    def __init__(self, inner: Future) -> None:
        super().__init__()
        inner.add_done_callback(self._inner_done)

    def _inner_done(self, inner: Any) -> None:
        if self.cancelled():
            return
        if inner.cancelled():
            self.cancel()
        elif inner.exception() is not None:
            self.set_exception(inner.exception())
        else:
            self.set_result(inner.result())


def shield(arg: Any) -> Future:
    inner = ensure_future(arg)
    return inner if inner.done() else _Shield(inner)


class _Waiter:
    def __init__(self, futures: list[Any], return_when: str) -> None:
        self.future = Future()
        self.left = len(futures)
        self.return_when = return_when

    def one_done(self, future: Any) -> None:
        self.left -= 1
        if self.left <= 0 or self.return_when == FIRST_COMPLETED or \
                (self.return_when == FIRST_EXCEPTION and not future.cancelled() and future.exception() is not None):
            if not self.future.done():
                self.future.set_result(None)


async def wait(fs: Any, *, timeout: Optional[float] = None, return_when: str = ALL_COMPLETED) -> tuple[set[Any], set[Any]]:
    futures: list[Any] = []
    for f in fs:
        if not isinstance(f, Future):
            raise TypeError("Passing coroutines is forbidden, use tasks explicitly.")
        if f not in futures:
            futures.append(f)
    if not futures:
        raise ValueError("Set of Tasks/Futures is empty.")
    if return_when not in (FIRST_COMPLETED, FIRST_EXCEPTION, ALL_COMPLETED):
        raise ValueError(f"Invalid return_when value: {return_when}")
    pending = [f for f in futures if not f.done()]
    enough = not pending or len(pending) < len(futures) and (return_when == FIRST_COMPLETED or return_when == FIRST_EXCEPTION and any(
        f.done() and not f.cancelled() and f.exception() is not None for f in futures))
    if not enough:
        waiter = _Waiter(pending, return_when)
        handle = None
        if timeout is not None:
            handle = get_running_loop().call_later(timeout, _set_unless_cancelled, waiter.future, None)
        for f in pending:
            f.add_done_callback(waiter.one_done)
        try:
            await waiter.future
        finally:
            if handle is not None:
                handle.cancel()
            for f in pending:
                f.remove_done_callback(waiter.one_done)
    done: set[Any] = set()
    rest: set[Any] = set()
    for f in futures:
        if f.done():
            done.add(f)
        else:
            rest.add(f)
    return done, rest


def as_completed(fs: Any, *, timeout: Optional[float] = None) -> Any:
    done: Queue = Queue()
    futures = [ensure_future(f) for f in fs]
    for f in futures:
        f.add_done_callback(done.put_nowait)
    for _ in futures:
        yield _next_completed(done, timeout)


async def _next_completed(done: Queue, limit: Optional[float]) -> Any:
    if limit is None:
        return (await done.get()).result()
    return (await wait_for(done.get(), limit)).result()


class Timeout:
    def __init__(self, when: Optional[float]) -> None:
        self._when = when
        self._handle: Optional[Handle] = None
        self._task: Optional[Task] = None
        self._expired = False
        self._entered = False
        self._before = 0

    def when(self) -> Optional[float]:
        return self._when

    def expired(self) -> bool:
        return self._expired

    def reschedule(self, when: Optional[float]) -> None:
        self._when = when
        if self._handle is not None:
            self._handle.cancel()
            self._handle = None
        if when is not None:
            loop = get_running_loop()
            self._handle = loop.call_soon(self._on_timeout) if when <= loop.time() else loop.call_at(when, self._on_timeout)

    def _on_timeout(self) -> None:
        assert self._task is not None
        self._task.cancel()
        self._expired = True
        self._handle = None

    async def __aenter__(self) -> Timeout:
        if self._entered:
            raise RuntimeError("Timeout has already been entered")
        task = current_task()
        if task is None:
            raise RuntimeError("Timeout should be used inside a task")
        self._entered = True
        self._task = task
        self._before = task.cancelling()
        self.reschedule(self._when)
        return self

    async def __aexit__(self, kind: Any, value: Any, trace: Any) -> bool:
        if self._handle is not None:
            self._handle.cancel()
            self._handle = None
        if self._expired and self._task is not None:
            if self._task.uncancel() <= self._before and isinstance(value, CancelledError):
                raise TimeoutError from value
        return False


def timeout(delay: Optional[float]) -> Timeout:
    return Timeout(None if delay is None else get_running_loop().time() + delay)


def timeout_at(when: Optional[float]) -> Timeout:
    return Timeout(when)


async def wait_for(fut: Any, timeout: Optional[float]) -> Any:
    if timeout is not None and timeout <= 0:
        future = ensure_future(fut)
        if future.done():
            return future.result()
        future.cancel()
        try:
            await future
        except CancelledError as e:
            raise TimeoutError from e
        return future.result()
    async with Timeout(None if timeout is None else get_running_loop().time() + timeout):
        return await fut


class TaskGroup:
    def __init__(self) -> None:
        self._entered = False
        self._exiting = False
        self._aborting = False
        self._parent: Optional[Task] = None
        self._asked = False
        self._tasks: list[Task] = []
        self._errors: list[Any] = []
        self._waiter: Optional[Future] = None

    async def __aenter__(self) -> TaskGroup:
        if self._entered:
            raise RuntimeError("TaskGroup has already been entered")
        self._entered = True
        self._parent = current_task()
        return self

    def create_task(self, coro: Any, *, name: Any = None) -> Task:
        if not self._entered:
            raise RuntimeError("TaskGroup has not been entered")
        if self._exiting and not self._tasks:
            raise RuntimeError("TaskGroup is finished")
        if self._aborting:
            raise RuntimeError("TaskGroup is shutting down")
        task = create_task(coro, name=name)
        self._tasks.append(task)
        task.add_done_callback(self._one_done)
        return task

    def _abort(self) -> None:
        self._aborting = True
        for task in self._tasks:
            if not task.done():
                task.cancel()

    def _one_done(self, task: Any) -> None:
        self._tasks.remove(task)
        if self._waiter is not None and not self._tasks and not self._waiter.done():
            self._waiter.set_result(True)
        if task.cancelled() or task.exception() is None:
            return
        self._errors.append(task.exception())
        if not self._aborting and not self._asked and self._parent is not None:
            self._abort()
            self._asked = True
            self._parent.cancel()

    async def __aexit__(self, kind: Any, value: Any, trace: Any) -> bool:
        self._exiting = True
        parent = self._parent
        assert parent is not None
        cancelled: Any = value if isinstance(value, CancelledError) else None
        if self._asked and parent.uncancel() == 0:
            cancelled = None
        if value is not None and not self._aborting:
            self._abort()
        while self._tasks:
            if self._waiter is None:
                self._waiter = Future()
            try:
                await self._waiter
            except CancelledError as e:
                if not self._aborting:
                    cancelled = e
                    self._abort()
            self._waiter = None
        if cancelled is not None and not self._errors:
            raise cancelled
        if value is not None and not isinstance(value, CancelledError):
            self._errors.append(value)
        if self._errors:
            if self._asked and parent._must_cancel:
                parent.uncancel()
            raise ExceptionGroup("unhandled errors in a TaskGroup", self._errors)
        return False


# ---- Locks -----------------------------------------------------------------
class Lock:
    def __init__(self) -> None:
        self._locked = False
        self._waiters: deque[Future] = deque()

    def locked(self) -> bool:
        return self._locked

    async def acquire(self) -> bool:
        if not self._locked and all(w.cancelled() for w in self._waiters):
            self._locked = True
            return True
        future = Future()
        self._waiters.append(future)
        try:
            try:
                await future
            finally:
                self._waiters.remove(future)
        except CancelledError:
            if not self._locked:
                self._wake_one()
            raise
        self._locked = True
        return True

    def release(self) -> None:
        if not self._locked:
            raise RuntimeError("Lock is not acquired.")
        self._locked = False
        self._wake_one()

    def _wake_one(self) -> None:
        if self._waiters and not self._waiters[0].done():
            self._waiters[0].set_result(True)

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: Any, value: Any, trace: Any) -> None:
        self.release()


class Event:
    def __init__(self) -> None:
        self._value = False
        self._waiters: list[Future] = []

    def is_set(self) -> bool:
        return self._value

    def set(self) -> None:
        if not self._value:
            self._value = True
            for future in self._waiters:
                if not future.done():
                    future.set_result(True)

    def clear(self) -> None:
        self._value = False

    async def wait(self) -> bool:
        if self._value:
            return True
        future = Future()
        self._waiters.append(future)
        try:
            await future
            return True
        finally:
            self._waiters.remove(future)


class Condition:
    def __init__(self, lock: Optional[Lock] = None) -> None:
        self._lock = lock if lock is not None else Lock()
        self._waiters: deque[Future] = deque()

    def locked(self) -> bool:
        return self._lock.locked()

    async def acquire(self) -> bool:
        return await self._lock.acquire()

    def release(self) -> None:
        self._lock.release()

    async def __aenter__(self) -> None:
        await self._lock.acquire()

    async def __aexit__(self, kind: Any, value: Any, trace: Any) -> None:
        self._lock.release()

    async def wait(self) -> bool:
        if not self._lock.locked():
            raise RuntimeError("cannot wait on un-acquired lock")
        self._lock.release()
        future = Future()
        try:
            self._waiters.append(future)
            try:
                await future
                return True
            finally:
                self._waiters.remove(future)
        finally:
            await self._lock.acquire()

    async def wait_for(self, predicate: Any) -> Any:
        result = predicate()
        while not result:
            await self.wait()
            result = predicate()
        return result

    def notify(self, n: int = 1) -> None:
        if not self._lock.locked():
            raise RuntimeError("cannot notify on un-acquired lock")
        woken = 0
        for future in self._waiters:
            if woken >= n:
                break
            if not future.done():
                woken += 1
                future.set_result(False)

    def notify_all(self) -> None:
        self.notify(len(self._waiters))


class Semaphore:
    def __init__(self, value: int = 1) -> None:
        if value < 0:
            raise ValueError("Semaphore initial value must be >= 0")
        self._value = value
        self._waiters: deque[Future] = deque()

    def locked(self) -> bool:
        return self._value == 0 or any(not w.cancelled() for w in self._waiters)

    async def acquire(self) -> bool:
        if not self.locked():
            self._value -= 1
            return True
        future = Future()
        self._waiters.append(future)
        try:
            try:
                await future
            finally:
                self._waiters.remove(future)
        except CancelledError:
            if future.done() and not future.cancelled():
                self._value += 1
            self._wake()
            raise
        self._wake()
        return True

    def release(self) -> None:
        self._value += 1
        self._wake()

    def _wake(self) -> None:
        for future in self._waiters:
            if self._value <= 0:
                return
            if not future.done():
                self._value -= 1
                future.set_result(True)

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: Any, value: Any, trace: Any) -> None:
        self.release()


class BoundedSemaphore(Semaphore):
    def __init__(self, value: int = 1) -> None:
        super().__init__(value)
        self._bound = value

    def release(self) -> None:
        if self._value >= self._bound:
            raise ValueError("BoundedSemaphore released too many times")
        super().release()


# ---- Queues ----------------------------------------------------------------
class Queue:
    def __init__(self, maxsize: int = 0) -> None:
        self._maxsize = maxsize
        self._getters: deque[Future] = deque()
        self._putters: deque[Future] = deque()
        self._unfinished = 0
        self._finished = Event()
        self._finished.set()
        self._items: deque[Any] = deque()

    def _put(self, item: Any) -> None:
        self._items.append(item)

    def _get(self) -> Any:
        return self._items.popleft()

    def qsize(self) -> int:
        return len(self._items)

    @property
    def maxsize(self) -> int:
        return self._maxsize

    def empty(self) -> bool:
        return self.qsize() == 0

    def full(self) -> bool:
        return self._maxsize > 0 and self.qsize() >= self._maxsize

    def _wake(self, waiters: deque[Future]) -> None:
        while waiters:
            waiter = waiters.popleft()
            if not waiter.done():
                waiter.set_result(None)
                break

    async def put(self, item: Any) -> None:
        while self.full():
            putter = Future()
            self._putters.append(putter)
            try:
                await putter
            except BaseException:
                putter.cancel()
                if putter in self._putters:
                    self._putters.remove(putter)
                if not self.full() and not putter.cancelled():
                    self._wake(self._putters)
                raise
        self.put_nowait(item)

    def put_nowait(self, item: Any) -> None:
        if self.full():
            raise QueueFull
        self._put(item)
        self._unfinished += 1
        self._finished.clear()
        self._wake(self._getters)

    async def get(self) -> Any:
        while self.empty():
            getter = Future()
            self._getters.append(getter)
            try:
                await getter
            except BaseException:
                getter.cancel()
                if getter in self._getters:
                    self._getters.remove(getter)
                if not self.empty() and not getter.cancelled():
                    self._wake(self._getters)
                raise
        return self.get_nowait()

    def get_nowait(self) -> Any:
        if self.empty():
            raise QueueEmpty
        item = self._get()
        self._wake(self._putters)
        return item

    def task_done(self) -> None:
        if self._unfinished <= 0:
            raise ValueError("task_done() called too many times")
        self._unfinished -= 1
        if self._unfinished == 0:
            self._finished.set()

    async def join(self) -> None:
        if self._unfinished > 0:
            await self._finished.wait()


class PriorityQueue(Queue):
    def __init__(self, maxsize: int = 0) -> None:
        super().__init__(maxsize)
        self._heap: list[Any] = []

    def qsize(self) -> int:
        return len(self._heap)

    def _put(self, item: Any) -> None:
        heapq.heappush(self._heap, item)

    def _get(self) -> Any:
        return heapq.heappop(self._heap)


class LifoQueue(Queue):
    def _get(self) -> Any:
        return self._items.pop()
