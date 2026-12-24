// Python's `concurrent.futures` module: ThreadPoolExecutor, Future, wait...
#pragma once

#include <memory>

#include "mod_threading.hpp"

namespace py::concurrent_futures {

inline const Str FIRST_COMPLETED = "FIRST_COMPLETED";
inline const Str FIRST_EXCEPTION = "FIRST_EXCEPTION";
inline const Str ALL_COMPLETED = "ALL_COMPLETED";

using TimeoutError = py::TimeoutError;

#define X(name, base)                                                                \
  class name : public PYRT_BASE base {                                                         \
   public:                                                                           \
    Str py_type_name() override { return #name; }                                    \
    std::string_view py_module() override { return "concurrent.futures._base"; }     \
  };
X(CancelledError, Exception)
X(InvalidStateError, Exception)
X(BrokenExecutor, RuntimeError)
#undef X

// ---- Future ----------------------------------------------------------------------------
// The object behind every Future<T>.  The result is kept in a TypedFuture<T>, so
// that Future<int> and Future<Any> handles can share one object.
class FutureObj : public Object {
 public:
  enum class State { Pending, Running, Cancelled, Finished };

  bool done() const { return state_ == State::Cancelled || state_ == State::Finished; }
  bool running() const { return state_ == State::Running; }
  bool cancelled() const { return state_ == State::Cancelled; }
  bool cancel() {
    if (state_ == State::Cancelled) return true;
    if (state_ != State::Pending) return false;
    complete(State::Cancelled);
    return true;
  }
  bool start_running() {  // set_running_or_notify_cancel()
    if (state_ == State::Cancelled) return false;
    if (state_ != State::Pending) throw_error<RuntimeError>("Future in unexpected state");
    state_ = State::Running;
    return true;
  }
  void fail(Ref<BaseException> exception) {
    check_unfinished();
    exception_ = std::move(exception);
    complete(State::Finished);
  }

  // Blocks until done; TimeoutError after the deadline, CancelledError if cancelled.
  void wait(const Any& timeout) {
    const sync::Deadline deadline = sync::deadline_after(timeout);
    while (!done())
      if (!waiters_.wait(deadline) && !done()) throw_new<TimeoutError>();
    if (cancelled()) throw_new<CancelledError>();
  }
  const Ref<BaseException>& exception() const { return exception_; }

  // Runs `callback` when the future is done, now if it already is.
  void on_done(std::function<void()> callback) {
    if (done()) callback();
    else callbacks_.push_back(std::move(callback));
  }

  virtual Any boxed_result() = 0;
  virtual void set_boxed(const Any& value) = 0;

  // An exception in a callback is reported and otherwise ignored, as in CPython.
  template <class F, class X>
  static void run_callback(F&& callback, const X& future) {
    try {
      callback();
    } catch (const Raised& error) {
      std::string text = "exception calling callback for " + repr(future).to_std() + "\n";
      py::detail::append_traceback(text, *error.exc());
      write_err(text);
    }
  }

  Str py_type_name() override { return "Future"; }
  std::string_view py_module() override { return "concurrent.futures._base"; }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "result" || name == "exception") {
      wait(BoundArgs(name, args, {"timeout"}, 0).get<Any>(0, None));
      if (name == "exception") return exception_;
      if (exception_) raise(exception_);
      return boxed_result();
    }
    if (name == "done") return done();
    if (name == "running") return running();
    if (name == "cancelled") return cancelled();
    if (name == "cancel") return cancel();
    if (name == "add_done_callback") {
      const Any fn = BoundArgs(name, args, {"fn"}, 1)[0], self(static_cast<Object*>(this));
      on_done([fn, self] { run_callback([&] { fn.call(self); }, self); });
      return Any();
    }
    return Object::py_call_method(name, args);
  }

 protected:
  void check_unfinished() const {
    if (done()) throw_error<InvalidStateError>(std::string(cancelled() ? "CANCELLED" : "FINISHED") + ": " +
                                               const_cast<FutureObj*>(this)->py_repr().to_std());
  }
  void complete(State state) {
    state_ = state;
    waiters_.notify_all();
    const Ref<FutureObj> keep_alive = self(this);
    for (const auto& callback : std::exchange(callbacks_, {})) callback();
  }

 private:
  State state_ = State::Pending;
  Ref<BaseException> exception_;
  std::vector<std::function<void()>> callbacks_;
  sync::WaitQueue waiters_;
};

template <class T>
class TypedFuture final : public FutureObj {
 public:
  void finish(T value) {
    check_unfinished();
    value_ = std::move(value);
    complete(State::Finished);
  }
  const T& value() const { return *value_; }
  Any boxed_result() override { return *value_; }
  void set_boxed(const Any& value) override { finish(cast<T>(value)); }

 private:
  std::optional<T> value_;
};

template <class T>
class Future {
 public:
  using value_type = T;
  using py_value_tag = void;
  static constexpr const char* py_name = "Future";

  Future() noexcept = default;
  Future(NoneType) noexcept {}
  explicit Future(FutureObj* p) noexcept : p_(p) {}
  template <class U>
    requires(!std::same_as<U, T>)
  Future(const Future<U>& other) noexcept : p_(other.get()) {}
  static Future make() { return Future(new TypedFuture<T>); }

  FutureObj* get() const noexcept { return p_.get(); }

  T result(const Any& timeout = None) const {
    p_->wait(timeout);
    if (p_->exception()) raise(p_->exception());
    if (const auto* typed = dynamic_cast<TypedFuture<T>*>(p_.get())) return typed->value();
    return cast<T>(p_->boxed_result());
  }
  Ref<BaseException> exception(const Any& timeout = None) const {
    p_->wait(timeout);
    return p_->exception();
  }
  bool done() const { return p_->done(); }
  bool running() const { return p_->running(); }
  bool cancelled() const { return p_->cancelled(); }
  bool cancel() const { return p_->cancel(); }
  void set_result(T value) const {
    if (auto* typed = dynamic_cast<TypedFuture<T>*>(p_.get())) typed->finish(std::move(value));
    else p_->set_boxed(value);
  }
  template <class E>
  void set_exception(const Ref<E>& exception) const { p_->fail(exception); }
  bool set_running_or_notify_cancel() const { return p_->start_running(); }

  template <class F>
  void add_done_callback(F callback) const {
    p_->on_done([callback = std::move(callback), future = *this]() mutable {
      FutureObj::run_callback([&] { callback(future); }, future);
    });
  }

 private:
  Ref<FutureObj> p_;
};

// ---- ThreadPoolExecutor -------------------------------------------------------------------
namespace detail {

// fn(args...); None instead of void.
template <class F, class... A>
auto call(F& fn, A&... args) {
  if constexpr (std::invocable<F&, A&...>) {
    if constexpr (std::is_void_v<std::invoke_result_t<F&, A&...>>) return fn(args...), Any();
    else return std::decay_t<std::invoke_result_t<F&, A&...>>(fn(args...));
  } else {
    return Any(fn).call(args...);
  }
}

// What the executor shares with its worker threads.
class Pool : public Object {
 public:
  struct Work {
    Ref<FutureObj> future;
    std::function<void()> run;
  };

  std::deque<Work> work;
  std::vector<Ref<threading::Thread>> threads;
  Int idle = 0;          // workers waiting for work that is not yet spoken for
  bool closed = false;   // no new work: workers end when the queue is empty
  sync::WaitQueue waiters;

  void close() {
    closed = true;
    waiters.notify_all();
  }
  void join() {
    for (std::size_t i = 0; i < threads.size(); ++i) threads[i]->join();
  }
  void run_worker() {
    while (true) {
      if (work.empty()) {
        idle += 1;
        while (work.empty()) {
          if (closed) return;
          waiters.wait();
        }
      }
      Work item = std::move(work.front());
      work.pop_front();
      if (item.future->start_running()) item.run();
    }
  }
  Str py_type_name() override { return "_Pool"; }
};

inline std::vector<Ref<Pool>> pools;  // with threads that may still run
inline bool interpreter_shutdown = false;
inline void finish_pools() {
  interpreter_shutdown = true;
  for (const Ref<Pool>& pool : pools) pool->close();
  for (const Ref<Pool>& pool : std::exchange(pools, {})) pool->join();
}
inline Int pool_counter = 0;

}  // namespace detail

class ThreadPoolExecutor : public Object {
 public:
  explicit ThreadPoolExecutor(const Any& max_workers = None, const Str& thread_name_prefix = "")
      : max_workers_(max_workers.is_none() ? Int(std::min(32U, std::thread::hardware_concurrency() + 4))
                                           : cast<Int>(max_workers)),
        prefix_(thread_name_prefix) {
    if (max_workers_ <= 0) throw_error<ValueError>("max_workers must be greater than 0");
    if (!truthy(prefix_)) prefix_ = "ThreadPoolExecutor-" + str(detail::pool_counter);
    detail::pool_counter += 1;
  }
  ~ThreadPoolExecutor() override { pool_->close(); }

  template <class F, class... A>
  auto submit(F fn, A... args) {
    using R = decltype(detail::call(fn, args...));
    if (detail::interpreter_shutdown)
      throw_error<RuntimeError>("cannot schedule new futures after interpreter shutdown");
    if (pool_->closed) throw_error<RuntimeError>("cannot schedule new futures after shutdown");
    const Ref<TypedFuture<R>> future(new TypedFuture<R>);
    pool_->work.push_back({future, [future, fn = std::move(fn), ... args = std::move(args)]() mutable {
      try {
        future->finish(detail::call(fn, args...));
      } catch (const Raised& error) {
        if (future->done()) throw;
        future->fail(error.exc());
      }
    }});
    pool_->waiters.notify_one();
    add_worker();
    return Future<R>(future.get());
  }
  template <class... A>
  Future<Any> submit_kw(Any fn, const Dict<Str, Any>& kwargs, A... args) {
    Args call = Args::of(std::move(args)...);
    for (const auto& [name, value] : kwargs.items()) call.kw.emplace_back(name, value);
    return submit([fn = std::move(fn), call = std::move(call)] { return fn.call_args(call); });
  }

  template <class F, class A>
  auto map(F fn, const A& a, const Any& timeout = None, const Int& chunksize = 1) {
    if (chunksize < 1) throw_error<ValueError>("chunksize must be >= 1.");
    std::vector<decltype(submit(fn, *a.begin()))> futures;
    for (auto x : a) futures.push_back(submit(fn, x));
    return results(std::move(futures), sync::deadline_after(timeout));
  }
  template <class F, class A, class B>
  auto map2(F fn, const A& a, const B& b, const Any& timeout = None, const Int& chunksize = 1) {
    return map([fn = std::move(fn)](auto items) mutable { return detail::call(fn, items.template at<0>(), items.template at<1>()); },
               zip(a, b), timeout, chunksize);
  }
  template <class F, class A, class B, class C>
  auto map3(F fn, const A& a, const B& b, const C& c, const Any& timeout = None, const Int& chunksize = 1) {
    return map([fn = std::move(fn)](auto items) mutable {
                 return detail::call(fn, items.template at<0>(), items.template at<1>(), items.template at<2>());
               },
               zip(a, b, c), timeout, chunksize);
  }

  void shutdown(bool wait = true, bool cancel_futures = false) {
    if (cancel_futures)
      for (const auto& item : std::exchange(pool_->work, {})) item.future->cancel();
    pool_->close();
    if (!wait) return;
    pool_->join();
    std::erase_if(detail::pools, [this](const Ref<detail::Pool>& p) { return p.get() == pool_.get(); });
  }

  Ref<ThreadPoolExecutor> __enter__() { return self(this); }
  bool __exit__(const Any& = None, const Any& = None, const Any& = None) {
    shutdown();
    return false;
  }
  Any py_enter() override { return __enter__(); }
  bool py_exit(const Any&, const Any&, const Any&) override { return __exit__(); }

  Str py_type_name() override { return "ThreadPoolExecutor"; }
  std::string_view py_module() override { return "concurrent.futures.thread"; }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "submit" && !args.pos.empty()) {
      Args call = args;
      const Any fn = call.pos[0];
      call.pos.erase(call.pos.begin());
      return submit([fn, call = std::move(call)] { return fn.call_args(call); });
    }
    if (name == "map" && args.pos.size() >= 2) {
      Args options;
      options.kw = args.kw;
      const BoundArgs a("map", options, {"timeout", "chunksize"}, 0);
      if (a.has(1) && to_index(a[1]) < Int(1)) throw_error<ValueError>("chunksize must be >= 1.");
      const Any fn = args.pos[0];
      std::vector<Iter<Any>> sources;
      for (std::size_t i = 1; i < args.pos.size(); ++i) sources.push_back(Iter<Any>(args.pos[i]));
      const auto start = [&](Args call) { return submit([fn, call = std::move(call)] { return fn.call_args(call); }); };
      std::vector<decltype(start(Args()))> futures;
      for (bool more = true; more;) {
        Args call;
        for (const Iter<Any>& source : sources) {
          Any x;
          if (!(more = source.get()->py_step(x))) break;
          call.pos.push_back(x);
        }
        if (more) futures.push_back(start(std::move(call)));
      }
      return Any(results(std::move(futures), sync::deadline_after(a[0])));
    }
    if (name == "shutdown") {
      const BoundArgs a("shutdown", args, {"wait", "cancel_futures"}, 0);
      return shutdown(a.get<bool>(0, true), a.get<bool>(1, false)), Any();
    }
    return Object::py_call_method(name, args);
  }

 private:
  void add_worker() {
    if (pool_->idle > 0) {
      pool_->idle -= 1;
      return;
    }
    if (Int(pool_->threads.size()) >= max_workers_) return;
    if (pool_->threads.empty()) {
      if (detail::pools.empty() && !std::exchange(hooked_, true)) threading::detail::at_exit.push_back(detail::finish_pools);
      detail::pools.push_back(pool_);
    }
    auto worker = make<threading::Thread>(None, [pool = pool_] { pool->run_worker(); },
                                          prefix_ + "_" + str(Int(pool_->threads.size())));
    // Daemonic only for the exit code of threading: finish_pools() waits for it.
    worker->daemon = true;
    pool_->threads.push_back(worker);
    worker->start();
  }

  template <class T>
  static Iter<T> results(std::vector<Future<T>> futures, sync::Deadline deadline) {
    struct CancelRest {  // when the caller stops iterating
      std::vector<Future<T>>& futures;
      ~CancelRest() {
        for (const Future<T>& f : futures) f.cancel();
      }
    } cleanup{futures};
    for (std::size_t i = 0; i < futures.size(); ++i) {
      const Future<T> future = futures[i];
      if (!deadline) co_yield future.result();
      else co_yield future.result(std::chrono::duration<double>(*deadline - sync::Clock::now()).count());
    }
  }

  static inline bool hooked_ = false;
  Int max_workers_;
  Str prefix_;
  Ref<detail::Pool> pool_ = make<detail::Pool>();
};

// ---- Waiting for several futures -------------------------------------------------------------
namespace detail {
template <class T>
struct Completed {  // filled by callbacks of the futures
  std::deque<Future<T>> finished;
  sync::WaitQueue waiters;
};
template <class Futures>
using future_result = typename std::remove_cvref_t<decltype(*std::declval<const Futures&>().begin())>::value_type;

template <class T>
Iter<Future<T>> as_completed(Set<Future<T>> futures, sync::Deadline deadline) {
  const auto completed = std::make_shared<Completed<T>>();
  for (const auto& f : futures)
    f.get()->on_done([completed, f] {
      completed->finished.push_back(f);
      completed->waiters.notify_all();
    });
  const Int total = len(futures);
  for (Int left = total; left > 0; left -= 1) {
    while (completed->finished.empty())
      if (!completed->waiters.wait(deadline) && completed->finished.empty())
        throw_error<TimeoutError>(fmt("{} (of {}) futures unfinished", left, total).to_std());
    const Future<T> next = completed->finished.front();
    completed->finished.pop_front();
    co_yield next;
  }
}
}  // namespace detail

template <class Futures>
auto as_completed(const Futures& fs, const Any& timeout = None) {
  using T = detail::future_result<Futures>;
  return detail::as_completed<T>(Set<Future<T>>::make(fs), sync::deadline_after(timeout));
}

template <class Futures>
auto wait(const Futures& fs, const Any& timeout = None, const Str& return_when = ALL_COMPLETED) {
  using T = detail::future_result<Futures>;
  const bool first = eq(return_when, FIRST_COMPLETED), first_error = eq(return_when, FIRST_EXCEPTION);
  if (!first && !first_error && !eq(return_when, ALL_COMPLETED))
    throw_error<ValueError>("Invalid return condition: " + repr(return_when).to_std());
  const Set<Future<T>> all = Set<Future<T>>::make(fs);
  const sync::Deadline deadline = sync::deadline_after(timeout);
  const auto completed = std::make_shared<detail::Completed<T>>();
  for (const auto& f : all)
    f.get()->on_done([completed, f] {
      completed->finished.push_back(f);
      completed->waiters.notify_all();
    });
  const auto satisfied = [&] {
    const auto& finished = completed->finished;
    return Int(finished.size()) == len(all) || (first && !finished.empty()) ||
           (first_error && std::ranges::any_of(finished, [](const Future<T>& f) { return !f.cancelled() && f.get()->exception(); }));
  };
  while (!satisfied() && completed->waiters.wait(deadline)) {}
  Set<Future<T>> done = Set<Future<T>>::make(), not_done = Set<Future<T>>::make();
  for (const auto& f : all) (f.done() ? done : not_done).add(f);
  return Tuple<Set<Future<T>>, Set<Future<T>>>(done, not_done);
}

}  // namespace py::concurrent_futures
