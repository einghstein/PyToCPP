// Python's `threading` module, on POSIX threads that share the GIL (gil.hpp).
//
// class Worker(threading.Thread): the C++ class derives from
// py::threading::Thread and overrides `void run()`.
#pragma once

#include <functional>
#include <map>
#include <pthread.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <unordered_map>

#include "sync.hpp"

namespace py::threading {

using sync::Deadline;
using sync::deadline_after;
using sync::WaitQueue;

inline constexpr double TIMEOUT_MAX = 9223372036.0;
using ThreadError = RuntimeError;

class BrokenBarrierError : public PYRT_BASE RuntimeError {
 public:
  Str py_type_name() override { return "BrokenBarrierError"; }
  std::string_view py_module() override { return "threading"; }
};

inline Int get_ident() { return static_cast<std::int64_t>(::pthread_self()); }
inline Int get_native_id() { return static_cast<std::int64_t>(::syscall(SYS_gettid)); }

// ---- Binding `target(*args, **kwargs)` ---------------------------------------------
namespace detail {

template <class F, class A>
inline constexpr bool applies = false;
template <class F, class... A>
inline constexpr bool applies<F, Tuple<A...>> = std::invocable<F&, A...>;

template <class F>
Str callable_name(const F& f) {
  if constexpr (std::same_as<F, Any>) return f.hasattr("__name__") ? cast<Str>(f.getattr("__name__")) : Str();
  else if constexpr (requires { f.name(); }) return f.name();
  else if constexpr (std::same_as<F, NoneType>) return None;
  else return "<lambda>";
}

// Statically typed when `args` is a Tuple that fits, dynamic otherwise.
template <class F, class A, class K>
std::function<void()> bind_call(F target, A args, const K& kwargs) {
  if constexpr (applies<F, A> && std::same_as<K, NoneType> && !std::same_as<F, Any>) {
    return [target = std::move(target), args = std::move(args)]() mutable {
      [&]<std::size_t... I>(std::index_sequence<I...>) { target(args.template at<I>()...); }(
          std::make_index_sequence<A::size()>());
    };
  } else {
    Args call;
    if (!is_none(args))
      for (const auto& item : Iter<Any>(Any(args))) call.pos.push_back(item);
    if (const Any options(kwargs); !options.is_none())
      for (const auto& key : Iter<Any>(options)) call.kw.emplace_back(cast<Str>(key), options.getitem(key));
    return [target = Any(target), call = std::move(call)] { target.call_args(call); };
  }
}

}  // namespace detail

// ---- Thread ---------------------------------------------------------------------------
class Thread : public PYRT_BASE Object {
 public:
  Str name;
  bool daemon = false;

  template <class F = NoneType, class A = Tuple<>, class K = NoneType>
  void __init__(const Any& group = None, F target = {}, Str name = None, A args = {}, K kwargs = {},
                const Any& daemon = None);

  virtual void run() {
    if (!call_) return;
    // Let go of the target and its arguments as soon as the call is over.
    const auto call = std::exchange(call_, nullptr);
    call();
  }

  void start();
  void join(const Any& timeout = None);
  bool is_alive() const { return state_ == State::Started; }
  Any ident() const { return ident_; }
  Any native_id() const { return native_id_; }

  bool isDaemon() const { return daemon; }
  void setDaemon(bool value) { daemon = value; }
  Str getName() const { return name; }
  void setName(const Str& value) { name = value; }

  Str py_type_name() override { return "Thread"; }
  std::string_view py_module() override { return "threading"; }
  Str py_repr() override;
  Any py_getattr(std::string_view attribute) override;
  [[gnu::cold]] void py_setattr(std::string_view attribute, const Any& value) override;
  bool py_hasattr(std::string_view attribute) override {
    return attribute == "name" || attribute == "daemon" || attribute == "ident" || Object::py_hasattr(attribute);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override;

  // Values of threading.local() objects in this thread, by the object's number.
  std::unordered_map<std::uint64_t, std::map<std::string, Any, std::less<>>> py_locals;

 private:
  friend Ref<Thread> main_thread();
  friend void shutdown();
  enum class State { Uninitialised, Initial, Started, Stopped };

  static void* entry(void* self);
  void bootstrap();
  void finish() {
    state_ = State::Stopped;
    py_locals.clear();
    joiners_.notify_all();
  }

  std::function<void()> call_;
  State state_ = State::Uninitialised;
  Any ident_, native_id_;
  WaitQueue starter_, joiners_;
};

namespace detail {
inline thread_local Thread* current = nullptr;      // null in the main thread
inline std::vector<Ref<Thread>> running;            // started and not finished, without the main thread
inline std::vector<void (*)()> at_exit;             // run before non-daemon threads are joined
inline Int thread_counter = 0;
constexpr std::size_t kStackSize = std::size_t{64} << 20;
}  // namespace detail

inline Ref<Thread> main_thread() {
  static const Ref<Thread> thread = [] {
    class _MainThread : public Thread {
      Str py_type_name() override { return "_MainThread"; }
    };
    Ref<Thread> t(new _MainThread);
    t->name = "MainThread";
    t->state_ = Thread::State::Started;
    t->ident_ = get_ident();  // start() makes sure that this runs in the main thread
    t->native_id_ = get_native_id();
    return t;
  }();
  return thread;
}
inline Ref<Thread> current_thread() { return detail::current ? Ref<Thread>(detail::current) : main_thread(); }
inline Int active_count() { return Int(detail::running.size() + 1); }
inline List<Ref<Thread>> enumerate() {
  List<Ref<Thread>> threads{main_thread()};
  for (const Ref<Thread>& t : detail::running) threads.append(t);
  return threads;
}

// Called at the end of the program: waits for all non-daemon threads.
inline void shutdown() {
  for (std::size_t i = detail::at_exit.size(); i-- > 0;) detail::at_exit[i]();
  main_thread()->finish();
  while (true) {
    const auto next = std::ranges::find_if(detail::running, [](const Ref<Thread>& t) { return !t->daemon; });
    if (next == detail::running.end()) return;
    const Ref<Thread> thread = *next;
    thread->join();
  }
}

template <class F, class A, class K>
void Thread::__init__(const Any& group, F target, Str name, A args, K kwargs, const Any& daemon) {
  if (!group.is_none()) throw_error<AssertionError>("group argument must be None for now");
  this->daemon = daemon.is_none() ? current_thread()->daemon : truthy(daemon);
  state_ = State::Initial;
  if (name.is_none()) {
    detail::thread_counter += 1;
    name = "Thread-" + str(detail::thread_counter);
    if (!is_none(target))
      if (const Str function = detail::callable_name(target); !function.is_none()) name = name + " (" + function + ")";
  }
  this->name = name;
  if constexpr (!std::same_as<F, NoneType>)
    if (!is_none(target)) call_ = detail::bind_call(std::move(target), std::move(args), kwargs);
}

inline void Thread::start() {
  if (state_ == State::Uninitialised) throw_error<RuntimeError>("thread.__init__() not called");
  if (state_ != State::Initial) throw_error<RuntimeError>("threads can only be started once");
#ifdef PYRT_THREADS
  main_thread();  // while this is still certainly not a new thread
  shutdown_threads_hook = shutdown;
  state_ = State::Started;
  detail::running.push_back(self(this));

  pthread_attr_t attributes;
  ::pthread_attr_init(&attributes);
  ::pthread_attr_setstacksize(&attributes, detail::kStackSize);
  ::pthread_attr_setdetachstate(&attributes, PTHREAD_CREATE_DETACHED);
  pthread_t handle;
  const int error = ::pthread_create(&handle, &attributes, entry, this);
  ::pthread_attr_destroy(&attributes);
  if (error) {
    state_ = State::Initial;
    detail::running.pop_back();
    throw_error<RuntimeError>("can't start new thread");
  }
  // As in CPython, the new thread runs first, until it blocks or its time is up.
  while (ident_.is_none()) starter_.wait();
#else
  throw_error<RuntimeError>("can't start new thread: compiled without PYRT_THREADS");
#endif
}

inline void* Thread::entry([[maybe_unused]] void* self) {
#ifdef PYRT_THREADS
  pthread_attr_t attributes;
  void* stack = nullptr;
  std::size_t size = 0;
  ::pthread_getattr_np(::pthread_self(), &attributes);
  ::pthread_attr_getstack(&attributes, &stack, &size);
  ::pthread_attr_destroy(&attributes);
  watch_stack(stack);

  gil.acquire();
  static_cast<Thread*>(self)->bootstrap();
  gil.release();

  // Give back the signal stack that watch_stack() set up.
  stack_t none{}, old{};
  none.ss_flags = SS_DISABLE;
  if (::sigaltstack(&none, &old) == 0 && old.ss_sp) ::munmap(old.ss_sp, old.ss_size);
#endif
  return nullptr;
}

inline void Thread::bootstrap() {
  const Ref<Thread> keep_alive = self(this);
  detail::current = this;
  ident_ = get_ident();
  native_id_ = get_native_id();
  starter_.notify_all();
  try {
    run();
  } catch (const Raised& error) {
    if (!error.is<SystemExit>()) {
      std::string text = "Exception in thread " + name.to_std() + ":\n";
      py::detail::append_traceback(text, *error.exc());
      write_err(text);
    }
  }
  call_ = nullptr;
  std::erase_if(detail::running, [this](const Ref<Thread>& t) { return t.get() == this; });
  finish();
  detail::current = nullptr;
}

inline void Thread::join(const Any& timeout) {
  if (state_ == State::Uninitialised) throw_error<RuntimeError>("Thread.__init__() not called");
  if (state_ == State::Initial) throw_error<RuntimeError>("cannot join thread before it is started");
  if (current_thread().get() == this) throw_error<RuntimeError>("cannot join current thread");
  const Deadline deadline = deadline_after(timeout);
  while (is_alive() && joiners_.wait(deadline)) {}
}

inline Str Thread::py_repr() {
  const char* status = state_ == State::Started ? "started" : state_ == State::Stopped ? "stopped" : "initial";
  std::string text = "<" + py_type_name().to_std() + "(" + name.to_std() + ", " + status;
  if (daemon) text += " daemon";
  if (!ident_.is_none()) text += " " + str(ident_).to_std();
  return text + ")>";
}
inline Any Thread::py_getattr(std::string_view attribute) {
  if (attribute == "name") return name;
  if (attribute == "daemon") return daemon;
  if (attribute == "ident") return ident_;
  if (attribute == "native_id") return native_id_;
  return Object::py_getattr(attribute);
}
inline void Thread::py_setattr(std::string_view attribute, const Any& value) {
  if (attribute == "name") name = str(value);
  else if (attribute == "daemon") daemon = truthy(value);
  else Object::py_setattr(attribute, value);
}
inline Any Thread::py_call_method(std::string_view method, const Args& args) {
  if (method == "start") return start(), Any();
  if (method == "run") return run(), Any();
  if (method == "is_alive") return is_alive();
  if (method == "join") return join(BoundArgs("join", args, {"timeout"}, 0).get<Any>(0, None)), Any();
  return Object::py_call_method(method, args);
}

// ---- `with` support, shared by the classes below ------------------------------------------
template <class Self>
class ContextManager : public Object {
 public:
  bool __enter__() { return static_cast<Self*>(this)->acquire(); }
  bool __exit__(const Any& = None, const Any& = None, const Any& = None) {
    static_cast<Self*>(this)->release();
    return false;
  }
  Any py_enter() override { return __enter__(); }
  bool py_exit(const Any&, const Any&, const Any&) override { return __exit__(); }
  std::string_view py_module() override { return "threading"; }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    Self& self = static_cast<Self&>(*this);
    if (method == "acquire") {
      const BoundArgs a("acquire", args, {"blocking", "timeout"}, 0);
      if (a.has(1)) return self.acquire(a.get<bool>(0, true), a.get<double>(1));
      return self.acquire(a.get<bool>(0, true));
    }
    if (method == "release") {
      if constexpr (requires { self.release(Int(1)); })
        return self.release(BoundArgs("release", args, {"n"}, 0).template get<Int>(0, 1)), Any();
      return self.release(), Any();
    }
    return Object::py_call_method(method, args);
  }
};

// ---- Lock and RLock --------------------------------------------------------------------------
class _BaseLock : public ContextManager<_BaseLock> {
 public:
  virtual bool acquire(bool blocking = true, double timeout = -1) = 0;
  virtual void release() = 0;
  virtual bool locked() const = 0;

  // For Condition.wait(): give the lock up completely and take it back.
  virtual bool is_owned() const = 0;
  virtual std::int64_t release_all() = 0;
  virtual void reacquire(std::int64_t depth) = 0;

  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "locked") return locked();
    return ContextManager::py_call_method(method, args);
  }

 protected:
  static Deadline acquire_deadline(bool blocking, double timeout) {
    if (timeout == -1) return std::nullopt;
    if (!blocking) throw_error<ValueError>("can't specify a timeout for a non-blocking call");
    if (timeout < 0) throw_error<ValueError>("timeout value must be a non-negative number");
    return deadline_after(timeout);
  }
};

class Lock : public _BaseLock {
 public:
  bool acquire(bool blocking = true, double timeout = -1) override {
    const Deadline deadline = acquire_deadline(blocking, timeout);
    while (locked_)
      if (!blocking || !waiters_.wait(deadline)) return false;
    return locked_ = true;
  }
  void release() override {
    if (!locked_) throw_error<RuntimeError>("release unlocked lock");
    locked_ = false;
    waiters_.notify_one();
  }
  bool locked() const override { return locked_; }
  bool is_owned() const override { return locked_; }
  std::int64_t release_all() override { return release(), 1; }
  void reacquire(std::int64_t) override { acquire(); }
  Str py_type_name() override { return "lock"; }

 private:
  bool locked_ = false;
  WaitQueue waiters_;
};

class RLock : public _BaseLock {
 public:
  bool acquire(bool blocking = true, double timeout = -1) override {
    const Deadline deadline = acquire_deadline(blocking, timeout);
    if (!is_owned())
      while (depth_ > 0)
        if (!blocking || !waiters_.wait(deadline)) return false;
    owner_ = ::pthread_self();
    ++depth_;
    return true;
  }
  void release() override {
    if (!is_owned()) throw_error<RuntimeError>("cannot release un-acquired lock");
    if (--depth_ == 0) waiters_.notify_one();
  }
  bool locked() const override { return depth_ > 0; }
  bool is_owned() const override { return depth_ > 0 && ::pthread_equal(owner_, ::pthread_self()); }
  std::int64_t release_all() override {
    const std::int64_t depth = std::exchange(depth_, 0);
    waiters_.notify_one();
    return depth;
  }
  void reacquire(std::int64_t depth) override {
    acquire();
    depth_ = depth;
  }
  Str py_type_name() override { return "RLock"; }

 private:
  pthread_t owner_{};
  std::int64_t depth_ = 0;
  WaitQueue waiters_;
};

// ---- Condition ----------------------------------------------------------------------------------
class Condition : public ContextManager<Condition> {
 public:
  explicit Condition(Ref<_BaseLock> lock = None) : lock_(lock ? std::move(lock) : Ref<_BaseLock>(make<RLock>())) {}

  bool acquire(bool blocking = true, double timeout = -1) { return lock_->acquire(blocking, timeout); }
  void release() { lock_->release(); }

  bool wait(const Any& timeout = None) { return wait_until(deadline_after(timeout)); }

  // Returns the last value of the predicate.
  template <class P>
  auto wait_for(P predicate, const Any& timeout = None) {
    const Deadline deadline = deadline_after(timeout);
    auto result = predicate();
    while (!truthy(result)) {
      if (deadline && sync::Clock::now() >= *deadline) break;
      wait_until(deadline);
      result = predicate();
    }
    return result;
  }

  void notify(const Int& n = 1) {
    if (!lock_->is_owned()) throw_error<RuntimeError>("cannot notify on un-acquired lock");
    if (n > 0) waiters_.notify(static_cast<std::size_t>(n.to_i64()));
  }
  void notify_all() { notify(Int(waiters_.size())); }

  Str py_type_name() override { return "Condition"; }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "wait") return wait(BoundArgs("wait", args, {"timeout"}, 0).get<Any>(0, None));
    if (method == "notify") return notify(BoundArgs("notify", args, {"n"}, 0).get<Int>(0, 1)), Any();
    if (method == "notify_all") return notify_all(), Any();
    if (method == "wait_for") {
      const BoundArgs a("wait_for", args, {"predicate", "timeout"}, 1);
      return Any(wait_for([&] { return a[0].call(); }, a[1]));
    }
    return ContextManager::py_call_method(method, args);
  }

 private:
  bool wait_until(const Deadline& deadline) {
    if (!lock_->is_owned()) throw_error<RuntimeError>("cannot wait on un-acquired lock");
    const std::int64_t depth = lock_->release_all();
    const bool notified = waiters_.wait(deadline);
    lock_->reacquire(depth);
    return notified;
  }

  Ref<_BaseLock> lock_;
  WaitQueue waiters_;
};

// ---- Semaphores -----------------------------------------------------------------------------------
class Semaphore : public ContextManager<Semaphore> {
 public:
  explicit Semaphore(const Int& value = 1) : value_(value) {
    if (value < 0) throw_error<ValueError>("semaphore initial value must be >= 0");
  }
  bool acquire(bool blocking = true, const Any& timeout = None) {
    if (!blocking && !timeout.is_none()) throw_error<ValueError>("can't specify timeout for non-blocking acquire");
    const Deadline deadline = deadline_after(timeout);
    while (value_ == 0)
      if (!blocking || !waiters_.wait(deadline)) return false;
    value_ -= 1;
    return true;
  }
  virtual void release(const Int& n = 1) {
    if (n < 1) throw_error<ValueError>("n must be one or more");
    value_ += n;
    waiters_.notify(static_cast<std::size_t>(n.to_i64()));
  }
  Str py_type_name() override { return "Semaphore"; }

 protected:
  Int value_;

 private:
  WaitQueue waiters_;
};

class BoundedSemaphore : public Semaphore {
 public:
  explicit BoundedSemaphore(const Int& value = 1) : Semaphore(value), limit_(value) {}
  void release(const Int& n = 1) override {
    if (n >= 1 && value_ + n > limit_) throw_error<ValueError>("Semaphore released too many times");
    Semaphore::release(n);
  }
  Str py_type_name() override { return "BoundedSemaphore"; }

 private:
  Int limit_;
};

// ---- Event ------------------------------------------------------------------------------------------
class Event : public Object {
 public:
  bool is_set() const { return set_; }
  void set() {
    set_ = true;
    waiters_.notify_all();
  }
  void clear() { set_ = false; }
  bool wait(const Any& timeout = None) {
    if (!set_ && waiters_.wait(deadline_after(timeout))) return true;
    return set_;
  }
  Str py_type_name() override { return "Event"; }
  std::string_view py_module() override { return "threading"; }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "is_set") return is_set();
    if (method == "set") return set(), Any();
    if (method == "clear") return clear(), Any();
    if (method == "wait") return wait(BoundArgs("wait", args, {"timeout"}, 0).get<Any>(0, None));
    return Object::py_call_method(method, args);
  }

 private:
  bool set_ = false;
  WaitQueue waiters_;
};

// ---- Barrier ------------------------------------------------------------------------------------------
class Barrier : public Object {
 public:
  explicit Barrier(const Int& parties) : Barrier(parties, None) {}
  template <class F>
  Barrier(const Int& parties, F action, const Any& timeout = None) : parties_(parties), timeout_(timeout) {
    if (parties < 1) throw_error<ValueError>("parties must be > 0");
    if constexpr (!std::same_as<F, NoneType>)
      if (!is_action_none(action)) action_ = [action = std::move(action)]() mutable { action(); };
  }

  Int wait(const Any& timeout = None) {
    if (broken_) throw_new<BrokenBarrierError>();
    const std::shared_ptr<Round> round = round_;
    const Int index = waiting_;
    waiting_ += 1;
    if (waiting_ == parties_) {
      if (action_) {
        try {
          action_();
        } catch (...) {
          abort();
          throw;
        }
      }
      round->complete = true;
      start_round();
      return index;
    }
    const Deadline deadline = deadline_after(timeout.is_none() ? timeout_ : timeout);
    while (!round->complete && !round->broken)
      if (!waiters_.wait(deadline) && !round->complete && !round->broken) abort();
    if (round->broken) throw_new<BrokenBarrierError>();
    return index;
  }
  void reset() {
    round_->broken = true;
    broken_ = false;
    start_round();
  }
  void abort() {
    round_->broken = true;
    broken_ = true;
    waiting_ = 0;
    waiters_.notify_all();
  }
  Int parties() const { return parties_; }
  Int n_waiting() const { return waiting_; }
  bool broken() const { return broken_; }
  [[gnu::cold]] Any py_getattr(std::string_view name) override {
    if (name == "parties") return parties();
    if (name == "n_waiting") return n_waiting();
    if (name == "broken") return broken();
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "wait") return wait(BoundArgs("wait", args, {"timeout"}, 0).get<Any>(0, None));
    if (method == "reset" && args.pos.empty()) return reset(), Any();
    if (method == "abort" && args.pos.empty()) return abort(), Any();
    return Object::py_call_method(method, args);
  }
  Str py_type_name() override { return "Barrier"; }
  std::string_view py_module() override { return "threading"; }

 private:
  struct Round {
    bool complete = false, broken = false;
  };
  template <class F>
  static bool is_action_none(const F& f) {
    if constexpr (PyValue<F>) return is_none(f);
    else return false;
  }
  void start_round() {
    round_ = std::make_shared<Round>();
    waiting_ = 0;
    waiters_.notify_all();
  }

  Int parties_, waiting_ = 0;
  Any timeout_;
  std::function<void()> action_;
  std::shared_ptr<Round> round_ = std::make_shared<Round>();
  bool broken_ = false;
  WaitQueue waiters_;
};

// ---- Timer ---------------------------------------------------------------------------------------------
class Timer : public PYRT_BASE Thread {
 public:
  template <class F, class A = Tuple<>, class K = NoneType>
  void __init__(double interval, F function, A args = {}, K kwargs = {}) {
    Thread::__init__();
    interval_ = interval;
    function_ = threading::detail::bind_call(std::move(function), std::move(args), kwargs);
  }
  void cancel() { finished_->set(); }
  void run() override {
    finished_->wait(interval_);
    if (!finished_->is_set()) function_();
    finished_->set();
  }
  Str py_type_name() override { return "Timer"; }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "cancel") return cancel(), Any();
    return Thread::py_call_method(method, args);
  }

 private:
  double interval_ = 0;
  std::function<void()> function_;
  Ref<Event> finished_ = make<Event>();
};

// ---- local() ---------------------------------------------------------------------------------------------
class _local : public Object {
 public:
  Str py_type_name() override { return "_local"; }
  std::string_view py_module() override { return "_thread"; }
  Any py_getattr(std::string_view name) override {
    const auto& values = here();
    if (const auto it = values.find(name); it != values.end()) return it->second;
    throw_attribute_error("_thread._local", name);
  }
  [[gnu::cold]] void py_setattr(std::string_view name, const Any& value) override { here()[std::string(name)] = value; }
  bool py_hasattr(std::string_view name) override { return here().contains(name); }

 private:
  std::map<std::string, Any, std::less<>>& here() const { return current_thread()->py_locals[number_]; }

  static inline std::uint64_t count_ = 0;
  std::uint64_t number_ = ++count_;
};
inline Any local() { return make<_local>(); }

}  // namespace py::threading
