// The global interpreter lock.
//
// Reference counts and containers are not atomic, so only the thread that holds
// the GIL may touch Python values, exactly as in CPython.  The program starts
// with the main thread holding it.
//
//   py::gil_check();       codegen puts this first in every loop body (and at
//                          the start of recursive functions that have no loop).
//                          One relaxed load; gives the GIL away when another
//                          thread has waited for a full switch interval (5 ms).
//   py::GilRelease free;   releases the GIL for the rest of the scope.  Every
//                          operation that blocks (sleep, join, lock, input...)
//                          does so inside such a scope and touches no Python
//                          value there.
//   py::shutdown_threads() run_main calls this once, after py_init() has
//                          returned or its uncaught exception (SystemExit too)
//                          has been reported, and before the final flush and
//                          exit: it waits for all non-daemon threads.
//
// Without PYRT_THREADS all of this compiles to nothing.
//
// This header needs only the standard library, so any runtime header may
// include it.
#pragma once

#ifdef PYRT_THREADS
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <mutex>
#endif

namespace py {

#ifdef PYRT_THREADS

// Waiting threads form a queue and release() hands the lock directly to the
// first one, so a spinning thread can never starve the others.
class Gil {
 public:
  void acquire() {
    std::unique_lock lock(mutex_);
    if (!held_) {
      held_ = true;
      return;
    }
    Waiter self;
    *tail_ = &self;
    tail_ = &self.next;
    std::uint64_t seen = switches_;
    while (!self.granted) {
      const auto status = self.wake.wait_for(lock, interval_);
      // Ask the holder to let go only if it has kept the lock for the whole interval.
      if (status == std::cv_status::timeout && !self.granted && switches_ == seen)
        drop_request_.store(true, std::memory_order_relaxed);
      seen = switches_;
    }
  }

  void release() {
    std::lock_guard lock(mutex_);
    drop_request_.store(false, std::memory_order_relaxed);
    Waiter* next = head_;
    if (!next) {
      held_ = false;
      return;
    }
    head_ = next->next;
    if (!head_) tail_ = &head_;
    ++switches_;
    next->granted = true;  // still `held_`, now by that thread
    next->wake.notify_one();
  }

  bool drop_requested() const noexcept { return drop_request_.load(std::memory_order_relaxed); }

  // Lets every thread that is already waiting run before the caller continues.
  void yield() {
    release();
    acquire();
  }

  double switch_interval() {
    std::lock_guard lock(mutex_);
    return std::chrono::duration<double>(interval_).count();
  }
  void set_switch_interval(double seconds) {
    std::lock_guard lock(mutex_);
    interval_ = std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::duration<double>(seconds));
  }

 private:
  struct Waiter {
    std::condition_variable wake;
    bool granted = false;
    Waiter* next = nullptr;
  };

  std::atomic<bool> drop_request_{false};
  std::mutex mutex_;  // guards everything below
  bool held_ = true;  // by the main thread
  Waiter* head_ = nullptr;
  Waiter** tail_ = &head_;
  std::uint64_t switches_ = 0;
  std::chrono::microseconds interval_{5000};
};

inline Gil gil;

inline void gil_check() {
  if (gil.drop_requested()) [[unlikely]] gil.yield();
}

class [[nodiscard]] GilRelease {
 public:
  GilRelease() { gil.release(); }
  ~GilRelease() { gil.acquire(); }
  GilRelease(const GilRelease&) = delete;
  GilRelease& operator=(const GilRelease&) = delete;
};

#else

inline void gil_check() {}

class [[nodiscard]] GilRelease {
 public:
  GilRelease() {}
  ~GilRelease() {}
  GilRelease(const GilRelease&) = delete;
  GilRelease& operator=(const GilRelease&) = delete;
};

#endif

// Set by mod_threading.hpp when the first thread starts.
inline void (*shutdown_threads_hook)() = nullptr;

inline void shutdown_threads() {
  if (shutdown_threads_hook) shutdown_threads_hook();
}

}  // namespace py
