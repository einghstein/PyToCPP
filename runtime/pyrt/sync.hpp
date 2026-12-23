// The building block of every blocking object: Lock, Event, Queue, Future...
//
// All state of those objects is touched only by the thread that holds the GIL, so
// it needs no locking of its own.  Blocking means: join a WaitQueue, give the GIL
// away, sleep until notified, take the GIL back.
#pragma once

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <optional>
#include <thread>

#include "pyrt.hpp"

namespace py::sync {

using Clock = std::chrono::steady_clock;
using Deadline = std::optional<Clock::time_point>;  // nullopt: wait for ever

inline Deadline deadline_after(double seconds) {
  if (std::isnan(seconds)) throw_error<ValueError>("Invalid value NaN (not a number)");
  if (seconds > 9223372036.0) throw_error<OverflowError>("timeout value is too large");
  return Clock::now() +
         std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(std::max(seconds, 0.0)));
}
// A Python `timeout` argument: None or a number of seconds.
inline Deadline deadline_after(const Any& timeout) {
  if (timeout.is_none()) return std::nullopt;
  return deadline_after(cast<double>(timeout));
}

class WaitQueue {
 public:
  // Sleeps until notified (true) or until the deadline has passed (false).
  bool wait(const Deadline& deadline = std::nullopt) {
#ifdef PYRT_THREADS
    Waiter self;
    waiters_.push_back(&self);
    {
      GilRelease unlocked;
      std::unique_lock lock(self.mutex);
      const auto woken = [&] { return self.woken; };
      if (deadline) self.wake.wait_until(lock, *deadline, woken);
      else self.wake.wait(lock, woken);
    }
    // A notification may still have arrived before the GIL was ours again.
    if (!self.woken) std::erase(waiters_, &self);
    return self.woken;
#else
    if (!deadline) throw_error<RuntimeError>("deadlock: waiting for ever in a program without threads");
    std::this_thread::sleep_until(*deadline);
    return false;
#endif
  }

#ifdef PYRT_THREADS
  void notify(std::size_t n) {
    for (; n > 0 && !waiters_.empty(); --n) {
      Waiter* waiter = waiters_.front();
      waiters_.pop_front();
      std::lock_guard lock(waiter->mutex);
      waiter->woken = true;
      waiter->wake.notify_one();
    }
  }
  std::size_t size() const { return waiters_.size(); }

 private:
  struct Waiter {
    std::mutex mutex;
    std::condition_variable wake;
    bool woken = false;
  };
  std::deque<Waiter*> waiters_;

 public:
#else
  void notify(std::size_t) {}
  std::size_t size() const { return 0; }
#endif
  void notify_one() { notify(1); }
  void notify_all() { notify(size()); }
};

}  // namespace py::sync
