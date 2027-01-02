// Iteration: the traits behind `for (T x : iterable)`, the type-erased
// iterator / generator py::Iter<T>, and helpers shared by all containers.
//
//   elem_t<X>            what iterating X yields (a Python value type)
//   value_t<T>           int -> Int, const char* -> Str, zip(...) -> Iter<...>
//   Iter<T>              nullable handle; also the C++20 coroutine return type
//   GenExp<T>            like Iter<T> for generator expressions: abandoning it
//                        does not raise GeneratorExit inside (much cheaper)
//   co_await py::gen_return(v); co_return;     `return v` in a generator
//   Any r = co_await py::yield_from(it);       `r = yield from it`
//   struct V : LazyView<V, T> { bool step(T& out); };   a lazy iterator
//   cursor(x)            pull iterator over any iterable: bool step(T& out)
//   each<T>(x)           view of x with every element converted to T
//
// Everything here owns what it iterates, so temporaries are safe.
#pragma once

#include <coroutine>
#include <exception>
#include <tuple>

#include "ops.hpp"

namespace py {

// ---- Errors for None used as a container -----------------------------------
[[noreturn]] void throw_none_attr(const char* method);       // AttributeError
[[noreturn]] void throw_none_item(const char* what);         // 'NoneType' object <what>
[[noreturn]] void throw_none_len();
[[noreturn]] void throw_unhashable(const char* type);        // unhashable type: 'list'
[[noreturn]] void throw_changed_size(const char* message);   // RuntimeError

// ---- Value types -----------------------------------------------------------
template <class T>
struct value_type_of {
  using type = T;
};
template <class T>
  requires(CInt<T> && !CBool<T>)
struct value_type_of<T> {
  using type = Int;
};
template <class T>
  requires CFloat<T>
struct value_type_of<T> {
  using type = double;
};
template <class T>
  requires(StrLike<T> && !std::same_as<T, Str>)
struct value_type_of<T> {
  using type = Str;
};
template <class T>
using value_t = typename value_type_of<std::decay_t<T>>::type;

// Types whose null handle means None.
template <class T>
inline constexpr bool is_nullable = !std::is_arithmetic_v<T> && !std::same_as<T, Int> && !std::same_as<T, Range>;
template <class... Ts>
inline constexpr bool is_nullable<Tuple<Ts...>> = false;

// The type inference gives to a slot that receives both an A and a B.
template <class A, class B>
struct join_type {
  using type = Any;
};
template <class A>
struct join_type<A, A> {
  using type = A;
};
template <class A>
  requires(is_nullable<A> && !std::same_as<A, NoneType>)
struct join_type<A, NoneType> {
  using type = A;
};
template <class A>
  requires(is_nullable<A> && !std::same_as<A, NoneType>)
struct join_type<NoneType, A> {
  using type = A;
};
// (x, y) or None: only a tuple of any length has a null handle.
template <class T, class... Ts>
  requires(!std::same_as<T, NoneType> && (std::same_as<T, Ts> && ...))
struct join_type<Tuple<T, Ts...>, NoneType> {
  using type = VTuple<T>;
};
template <class T, class... Ts>
  requires(!std::same_as<T, NoneType> && (std::same_as<T, Ts> && ...))
struct join_type<NoneType, Tuple<T, Ts...>> {
  using type = VTuple<T>;
};
#ifdef PYRT_FAST_FLOAT
template <>
struct join_type<Int, double> {
  using type = double;
};
template <>
struct join_type<double, Int> {
  using type = double;
};
#endif
template <class A, class B>
using join_t = typename join_type<value_t<A>, value_t<B>>::type;

// `T | None` as returned by d.get(k): T when a null handle can say None.
template <class T>
using optional_t = typename join_type<T, NoneType>::type;

// ---- Iterators and iterables -----------------------------------------------
struct IterEnd {};  // the end() of every Python iterator

template <class X>
concept HasMemberBegin = requires(X& x) { x.begin(); };
template <class X>
concept HasFreeBegin = !HasMemberBegin<X> && requires(X& x) { begin(x); };

template <class X>
auto iter_begin(X& x) {
  if constexpr (HasMemberBegin<X>) {
    return x.begin();
  } else {
    return begin(x);
  }
}

template <class X>
auto iter_end(X& x) {
  if constexpr (HasMemberBegin<X>) {
    return x.end();
  } else {
    return end(x);
  }
}

template <class X>
concept Iterable = !std::is_arithmetic_v<std::remove_cvref_t<X>> &&
                   (HasMemberBegin<std::remove_reference_t<X>> || HasFreeBegin<std::remove_reference_t<X>>);

template <class X>
using elem_t = value_t<decltype(*iter_begin(std::declval<std::remove_reference_t<X>&>()))>;

// Something with Python's iterator protocol: step(out) is false at the end.
template <class C>
concept Stepper = requires(C& c, typename C::value_type& out) {
  { c.step(out) } -> std::same_as<bool>;
};

// C++ iterator over a Stepper, used by range-for.
template <class C>
class StepIter {
 public:
  using value_type = typename C::value_type;
  explicit StepIter(C* source) : source_(source), ok_(source->step(value_)) {}
  value_type&& operator*() noexcept { return std::move(value_); }
  StepIter& operator++() {
    ok_ = source_->step(value_);
    return *this;
  }
  friend bool operator!=(const StepIter& it, IterEnd) noexcept { return it.ok_; }

 private:
  C* source_;
  value_type value_{};
  bool ok_;
};

// Base of lazy iterators.  Like Python's, they are consumed by iterating.
template <class Self, class T>
class LazyView {
 public:
  using value_type = T;
  using py_value_tag = void;
  StepIter<Self> begin() const { return StepIter<Self>(const_cast<Self*>(static_cast<const Self*>(this))); }
  IterEnd end() const noexcept { return {}; }
};
template <class V>
concept IsLazyView = requires { typename V::value_type; } && std::derived_from<V, LazyView<V, typename V::value_type>>;
template <class V>
  requires IsLazyView<V>
struct value_type_of<V> {
  using type = Iter<typename V::value_type>;
};

// Pull iterator over a positional C++ iterator (list, dict, str, range...),
// all of which own their container.
template <class It, class End, class T>
class PositionCursor {
 public:
  using value_type = T;
  PositionCursor(It it, End end) : it_(std::move(it)), end_(std::move(end)) {}
  bool step(T& out) {
    if (!it_) return false;
    if (started_) {
      ++*it_;
    }
    started_ = true;
    if (!(*it_ != end_)) {
      it_.reset();  // stays exhausted, and releases the container
      return false;
    }
    out = **it_;
    return true;
  }

 private:
  std::optional<It> it_;
  End end_;
  bool started_ = false;
};

template <class X>
auto cursor(X&& x) {
  using V = std::remove_cvref_t<X>;
  if constexpr (std::same_as<V, Any>) {
    return iter_any(x);
  } else if constexpr (Stepper<V>) {
    return V(std::forward<X>(x));
  } else if constexpr (requires { x.py_cursor(); }) {
    return x.py_cursor();
  } else {
    auto it = iter_begin(x);
    auto last = iter_end(x);
    return PositionCursor<decltype(it), decltype(last), elem_t<V>>(std::move(it), std::move(last));
  }
}
template <class X>
using cursor_t = decltype(cursor(std::declval<X>()));

// ---- Conversions ---------------------------------------------------------------
// Implicit conversion where C++ has one, otherwise the checked cast<T>().
template <class T, class U>
T to_value(U&& x) {
  if constexpr (std::convertible_to<U&&, T>) {
    return std::forward<U>(x);
  } else {
    return cast<T>(std::forward<U>(x));
  }
}

// ---- Iter<T> ---------------------------------------------------------------
template <class T>
class IterObj : public Object {
 public:
  virtual bool py_step(T& out) = 0;
  virtual bool py_send(const Any& value, T& out);  // generators only
  virtual bool py_throw(std::exception_ptr error, T& out);
  virtual void py_close() {}
  virtual Any py_return_value() { return Any(); }  // StopIteration.value
  IterObj<Any>* boxed = nullptr;                   // the one that stands for this in every Any

  Str py_type_name() override;
  bool py_is_a(std::string_view abc) override { return abc == "Iterable" || abc == "Iterator" || abc == "Hashable"; }
  Iter<Any> py_iter() override;
  Any py_next() override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;
};

template <class T, bool Cleanup>
class GeneratorObj;
template <class T, bool Cleanup>
struct GeneratorPromise;

template <class T>
class Iter {
 public:
  using value_type = T;
  using object_type = IterObj<T>;
  using promise_type = GeneratorPromise<T, true>;

  class iterator {
   public:
    using value_type = T;
    explicit iterator(Ref<IterObj<T>> source) : source_(std::move(source)), ok_(source_.get()->py_step(value_)) {}
    T&& operator*() noexcept { return std::move(value_); }
    iterator& operator++() {
      ok_ = source_.get()->py_step(value_);
      return *this;
    }
    friend bool operator!=(const iterator& it, IterEnd) noexcept { return it.ok_; }

   private:
    Ref<IterObj<T>> source_;
    T value_{};
    bool ok_;
  };

  Iter() noexcept = default;
  Iter(NoneType) noexcept {}
  explicit Iter(Ref<IterObj<T>> p) noexcept : p_(std::move(p)) {}
  explicit Iter(IterObj<T>* p) noexcept : p_(p) {}
  // From any iterable; elements are converted when their type differs.
  template <class X>
    requires(!std::same_as<std::remove_cvref_t<X>, Iter> && Iterable<X>)
  Iter(X&& x);
  static Iter from(Iter x) { return x; }
  static Iter make(Iter x) { return x; }

  IterObj<T>* get() const noexcept { return p_.get(); }

  iterator begin() const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not iterable");
    return iterator(p_);
  }
  IterEnd end() const noexcept { return {}; }

  bool step(T& out) const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not an iterator");
    return p_.get()->py_step(out);
  }
  T next() const {
    T out{};
    if (!step(out)) stop();
    return out;
  }
  T send(const Any& value) const {
    T out{};
    if (!obj("send").py_send(value, out)) stop();
    return out;
  }
  template <class E>
  T throw_(const Ref<E>& error) const {
    T out{};
    if (!obj("throw").py_throw(std::make_exception_ptr(Raised(error)), out)) stop();
    return out;
  }
  T throw_(const Any& error) const;  // an exception in a dynamic value
  void close() const { obj("close").py_close(); }

 private:
  IterObj<T>& obj(const char* method) const {
    if (!p_.get()) [[unlikely]] throw_none_attr(method);
    return *p_.get();
  }
  PYRT_COLD void stop() const {
    const Any value = p_.get()->py_return_value();
    if (is_none(value)) throw_stop_iteration();
    throw_stop_iteration(value);
  }

  Ref<IterObj<T>> p_;
};

// An Iter over any cursor.  Over another Iter it can be a generator, which keeps its methods.
template <class C>
inline constexpr bool kIsIter = false;
template <class T>
inline constexpr bool kIsIter<Iter<T>> = true;
template <class T, class C>
class CursorIter final : public IterObj<T> {
 public:
  explicit CursorIter(C c) : cursor_(std::move(c)) {
    if constexpr (kBoxes) cursor_.get()->boxed = this;
  }
  ~CursorIter() override {
    if constexpr (kBoxes) cursor_.get()->boxed = nullptr;
  }
  Int py_hash() override {
    if constexpr (kIsIter<C>) return cursor_.get()->py_hash();
    return Object::py_hash();
  }
  const void* py_identity() override {
    if constexpr (kIsIter<C>) return cursor_.get()->py_identity();
    return this;
  }
  const C& source() const { return cursor_; }
  bool py_step(T& out) override {
    using E = typename C::value_type;
    if constexpr (std::same_as<E, T>) {
      return cursor_.step(out);
    } else {
      return converted(out, [&](E& e) { return cursor_.step(e); });
    }
  }
  bool py_send(const Any& value, T& out) override {
    if constexpr (kIsIter<C>) {
      return converted(out, [&](auto& e) { return cursor_.get()->py_send(value, e); });
    } else {
      return IterObj<T>::py_send(value, out);
    }
  }
  bool py_throw(std::exception_ptr error, T& out) override {
    if constexpr (kIsIter<C>) {
      return converted(out, [&](auto& e) { return cursor_.get()->py_throw(error, e); });
    } else {
      return IterObj<T>::py_throw(error, out);
    }
  }
  void py_close() override {
    if constexpr (kIsIter<C>) cursor_.get()->py_close();
  }
  Any py_return_value() override {
    if constexpr (kIsIter<C>) return cursor_.get()->py_return_value();
    return Any();
  }

 private:
  static constexpr bool kBoxes = std::same_as<T, Any> && kIsIter<C>;
  template <class F>
  static bool converted(T& out, F step) {
    typename C::value_type e{};
    if (!step(e)) return false;
    out = cast<T>(std::move(e));
    return true;
  }
  C cursor_;
};

template <class T>
template <class X>
  requires(!std::same_as<std::remove_cvref_t<X>, Iter<T>> && Iterable<X>)
Iter<T>::Iter(X&& x) {
  if constexpr (std::same_as<std::remove_cvref_t<X>, Any> || Nullable<std::remove_cvref_t<X>>) {
    if (is_none(x)) return;
  }
  auto c = cursor(std::forward<X>(x));
  using C = decltype(c);
  if constexpr (std::same_as<C, Iter<T>>) {
    p_ = Ref<IterObj<T>>(c.get());
  } else if constexpr (std::same_as<T, Any> && kIsIter<C>) {
    IterObj<Any>* known = c.get()->boxed;
    p_ = Ref<IterObj<Any>>(known ? known : new CursorIter<T, C>(std::move(c)));
  } else {
    p_ = Ref<IterObj<T>>(new CursorIter<T, C>(std::move(c)));
  }
}

// ---- Generators ------------------------------------------------------------
struct GenReturn {
  Any value;
};
inline GenReturn gen_return(Any value) { return {std::move(value)}; }

template <class X>
struct YieldFrom {
  X iterable;
  bool in_try;
};
template <class X>
YieldFrom<std::decay_t<X>> yield_from(X&& x, bool in_try = false) {
  return {std::forward<X>(x), in_try};
}
// `co_yield in_try(x)`: a yield inside `try` or `with`.  Only there can the body notice that
// the generator is closed; anywhere else closing just destroys the frame.
template <class X>
struct InTry {
  X value;
};
template <class X>
InTry<std::decay_t<X>> in_try(X&& x) {
  return {std::forward<X>(x)};
}

template <class T, bool Cleanup>
struct PromiseBase {
  T* out = nullptr;               // where step() wants the next value
  Ref<IterObj<T>> delegate;       // the target of an active `yield from`
  Any sent;                       // argument of send()
  Any result;                     // `return` value
  std::exception_ptr injected;    // raised at the current yield (close, throw)
  std::exception_ptr error;       // escaped from the body
  bool guarded = false;           // the current yield is inside `try` or `with`

  std::suspend_always initial_suspend() noexcept { return {}; }
  std::suspend_always final_suspend() noexcept { return {}; }
  void unhandled_exception() noexcept { error = std::current_exception(); }
  void return_void() noexcept {}

  void rethrow_injected() {
    if (injected) [[unlikely]] std::rethrow_exception(std::exchange(injected, nullptr));
  }

  struct YieldAwaiter {
    PromiseBase& p;
    bool await_ready() const noexcept { return false; }
    void await_suspend(std::coroutine_handle<>) const noexcept {}
    auto await_resume() const {
      if constexpr (Cleanup) {
        p.rethrow_injected();
        return std::exchange(p.sent, Any());
      }
    }
  };
  template <class U>
  YieldAwaiter yield_value(U&& value) {
    *out = to_value<T>(std::forward<U>(value));
    guarded = false;
    return {*this};
  }
  template <class U>
  YieldAwaiter yield_value(InTry<U> x) {
    *out = to_value<T>(std::move(x.value));
    guarded = true;
    return {*this};
  }

  std::suspend_never await_transform(GenReturn r) {
    result = std::move(r.value);
    return {};
  }
  // `origin` is the iterable as written: its element type may differ from T, and the view
  // that converts the items does not carry the `return` value.
  template <class Origin>
  struct DelegateAwaiter {
    PromiseBase& p;
    Iter<T> source;
    Origin origin;
    bool await_ready() const { return !source.step(*p.out); }
    void await_suspend(std::coroutine_handle<>) const { p.delegate = Ref<IterObj<T>>(source.get()); }
    Any await_resume() const {
      p.rethrow_injected();
      if constexpr (requires { origin.get()->py_return_value(); }) return origin.get()->py_return_value();
      else return source.get()->py_return_value();
    }
  };
  template <class X>
  DelegateAwaiter<X> await_transform(YieldFrom<X> y) {
    Iter<T> source(y.iterable);
    if (!source.get()) throw_none_item("is not iterable");
    guarded = y.in_try;
    return {*this, std::move(source), std::move(y.iterable)};
  }
};

template <class T, bool Cleanup>
struct GeneratorPromise : PromiseBase<T, Cleanup> {
  auto get_return_object();
};

template <class T, bool Cleanup>
class GeneratorObj final : public IterObj<T> {
 public:
  using Promise = GeneratorPromise<T, Cleanup>;
  using Handle = std::coroutine_handle<Promise>;

  explicit GeneratorObj(Handle h) noexcept : h_(h) {}
  ~GeneratorObj() override {
    if (!h_) return;
    if constexpr (Cleanup) {
      if (started_) {
        try {
          py_close();
        } catch (...) {  // CPython reports and ignores it too
        }
      }
    }
    if (h_) h_.destroy();
  }

  bool py_step(T& out) override {
    if (!h_) return false;
    if (running_) [[unlikely]] throw_value_error("generator already executing");
    Promise& p = h_.promise();
    p.out = &out;
    if (p.delegate) [[unlikely]] {
      if (step_delegate(p, out)) return true;
    }
    running_ = started_ = true;
    h_.resume();
    running_ = false;
    if (h_.done()) [[unlikely]] {
      finish();
      return false;
    }
    return true;
  }

  bool py_send(const Any& value, T& out) override {
    if (!h_) return false;
    Promise& p = h_.promise();
    if (!started_ && !is_none(value)) throw_type_error("can't send non-None value to a just-started generator");
    if (p.delegate) {
      if (is_none(value)) return py_step(out);
      p.out = &out;
      running_ = true;
      bool more = false;
      try {
        more = p.delegate->py_send(value, out);
      } catch (...) {
        p.injected = std::current_exception();
      }
      running_ = false;
      if (more) return true;
      p.delegate = {};
      return py_step(out);
    }
    p.sent = value;
    return py_step(out);
  }

  bool py_throw(std::exception_ptr error, T& out) override {
    if (!h_ || !started_) {
      destroy();
      std::rethrow_exception(error);
    }
    Promise& p = h_.promise();
    if (p.delegate) {
      try {
        if (p.delegate->py_throw(error, out)) return true;
      } catch (...) {
        p.injected = std::current_exception();
      }
      p.delegate = {};
    } else {
      p.injected = error;
    }
    return py_step(out);
  }

  void py_close() override {
    if (!h_ || running_) return;
    if constexpr (Cleanup) {
      if (started_) {
        Promise& p = h_.promise();
        if (p.delegate) {
          p.delegate->py_close();
          p.delegate = {};
        }
        if (!p.guarded) return destroy();  // much faster than throwing
        p.injected = std::make_exception_ptr(Raised(py::make<GeneratorExit>()));
        T ignored{};
        try {
          if (!py_step(ignored)) return;
        } catch (Raised& e) {
          if (e.is<GeneratorExit>() || e.is<StopIteration>()) return;
          throw;
        }
        throw_error<RuntimeError>("generator ignored GeneratorExit");
      }
    }
    destroy();
  }

  Any py_return_value() override { return result_; }

 private:
  bool step_delegate(Promise& p, T& out) {
    running_ = true;
    try {
      if (p.delegate->py_step(out)) {
        running_ = false;
        return true;
      }
    } catch (...) {
      p.injected = std::current_exception();
    }
    running_ = false;
    p.delegate = {};
    return false;
  }
  void destroy() noexcept {
    if (h_) std::exchange(h_, nullptr).destroy();
  }
  // The body returned or raised: free the frame now, as CPython does.
  void finish() {
    std::exception_ptr error = std::move(h_.promise().error);
    result_ = std::move(h_.promise().result);
    destroy();
    if (!error) return;
    try {
      std::rethrow_exception(error);
    } catch (Raised& e) {
      if (!e.is<StopIteration>()) throw;
      raise(py::make<RuntimeError>("generator raised StopIteration"), e.exc());
    }
  }

  Handle h_;
  bool started_ = false;
  bool running_ = false;
  Any result_;
};

// Coroutine type for generator expressions (no try/with inside).
template <class T>
class GenExp {
 public:
  using py_value_tag = void;
  using value_type = T;
  using promise_type = GeneratorPromise<T, false>;
  using Obj = GeneratorObj<T, false>;
  explicit GenExp(Ref<Obj> p) noexcept : p_(std::move(p)) {}
  bool step(T& out) const { return p_.get()->py_step(out); }
  StepIter<GenExp> begin() const { return StepIter<GenExp>(const_cast<GenExp*>(this)); }
  IterEnd end() const noexcept { return {}; }
  operator Iter<T>() const { return Iter<T>(Ref<IterObj<T>>(p_)); }

 private:
  Ref<Obj> p_;
};
template <class T>
struct value_type_of<GenExp<T>> {
  using type = Iter<T>;
};

template <class T, bool Cleanup>
auto GeneratorPromise<T, Cleanup>::get_return_object() {
  using Obj = GeneratorObj<T, Cleanup>;
  Ref<Obj> p(new Obj(Obj::Handle::from_promise(*this)));
  if constexpr (Cleanup) {
    return Iter<T>(Ref<IterObj<T>>(p));
  } else {
    return GenExp<T>(p);
  }
}

// ---- Views -----------------------------------------------------------------
template <class T, class C>
struct EachView : LazyView<EachView<T, C>, T> {
  C source;
  explicit EachView(C c) : source(std::move(c)) {}
  bool step(T& out) {
    typename C::value_type e{};
    if (!source.step(e)) return false;
    out = cast<T>(std::move(e));
    return true;
  }
};
template <class T, class X>
auto each(X&& x) {
  return EachView<T, cursor_t<X>>(cursor(std::forward<X>(x)));
}

// ---- User classes and Any --------------------------------------------------
// An object with __next__; StopIteration ends the loop.
template <class C>
class UserCursor {
 public:
  using value_type = value_t<decltype(std::declval<C&>().__next__())>;
  explicit UserCursor(Ref<C> obj) : obj_(std::move(obj)) {}
  bool step(value_type& out) {
    try {
      out = obj_->__next__();
      return true;
    } catch (Raised& e) {
      if (!e.is<StopIteration>()) throw;
      return false;
    }
  }

 private:
  Ref<C> obj_;
};

// The old sequence protocol: __getitem__(0), (1), ... until IndexError.
template <class C>
class SequenceCursor {
 public:
  using value_type = value_t<decltype(std::declval<C&>().__getitem__(Int(0)))>;
  explicit SequenceCursor(Ref<C> obj) : obj_(std::move(obj)) {}
  bool step(value_type& out) {
    try {
      out = obj_->__getitem__(Int(i_));
      ++i_;
      return true;
    } catch (Raised& e) {
      if (!e.is<IndexError>() && !e.is<StopIteration>()) throw;
      return false;
    }
  }

 private:
  Ref<C> obj_;
  std::int64_t i_ = 0;
};

// A range-for iterator that owns its cursor.
template <class C>
class OwningIter {
 public:
  using value_type = typename C::value_type;
  explicit OwningIter(C c) : cursor_(std::move(c)), ok_(cursor_.step(value_)) {}
  value_type&& operator*() noexcept { return std::move(value_); }
  OwningIter& operator++() {
    ok_ = cursor_.step(value_);
    return *this;
  }
  friend bool operator!=(const OwningIter& it, IterEnd) noexcept { return it.ok_; }

 private:
  C cursor_;
  value_type value_{};
  bool ok_;
};

Iter<Any> iter_any(const Any& x);                  // iter(x); TypeError if impossible
Iter<Any> iter_object(Object* x);                  // same through Object::py_iter
Any next_any(const Any& x);                        // next(x)

template <class C>
auto cursor_object(const Ref<C>& x) {
  if (!x.get()) [[unlikely]] throw_none_item("is not iterable");
  if constexpr (requires { x->py_cursor(); }) {  // pygame's Vector2 and Rect
    return x->py_cursor();
  } else if constexpr (requires { x->__iter__(); }) {
    return cursor(x->__iter__());
  } else if constexpr (requires { x->__next__(); }) {
    return UserCursor<C>(x);
  } else if constexpr (requires { x->__getitem__(Int(0)); }) {
    return SequenceCursor<C>(x);
  } else {
    return iter_object(x.get());
  }
}
template <class C>
auto cursor(const Ref<C>& x) {
  // An iterator usually returns itself from __iter__: use __next__ directly.
  if constexpr (requires { { x->__iter__() } -> std::same_as<Ref<C>>; x->__next__(); }) {
    return UserCursor<C>(x->__iter__());
  } else {
    return cursor_object(x);
  }
}
template <class C>
auto cursor(Ref<C>&& x) {
  return cursor(static_cast<const Ref<C>&>(x));
}
template <class C>
auto cursor(Ref<C>& x) {
  return cursor(static_cast<const Ref<C>&>(x));
}
template <class C>
auto begin(const Ref<C>& x) {
  return OwningIter(cursor(x));
}
template <class C>
IterEnd end(const Ref<C>&) noexcept {
  return {};
}
inline Iter<Any>::iterator begin(const Any& x) { return iter_any(x).begin(); }
inline IterEnd end(const Any&) noexcept { return {}; }

// ---- iter() and next() -----------------------------------------------------
template <class X>
Iter<elem_t<X>> iter(X&& x) {
  if constexpr (std::same_as<std::remove_cvref_t<X>, Any> || Nullable<std::remove_cvref_t<X>>) {
    if (is_none(x)) [[unlikely]] throw_none_item("is not iterable");
  }
  return Iter<elem_t<X>>(std::forward<X>(x));
}

template <class F, class S>
struct CallableIter : LazyView<CallableIter<F, S>, value_t<decltype(std::declval<F&>()())>> {
  using T = value_t<decltype(std::declval<F&>()())>;
  F function;
  S sentinel;
  bool done = false;
  CallableIter(F f, S s) : function(std::move(f)), sentinel(std::move(s)) {}
  bool step(T& out) {
    if (done) return false;
    T value = function();
    if (eq(value, sentinel)) {
      done = true;
      return false;
    }
    out = std::move(value);
    return true;
  }
};
template <class F, class S>
  requires std::invocable<F&>
auto iter(F f, S sentinel) {
  return CallableIter<F, value_t<S>>(std::move(f), std::move(sentinel));
}

template <class X>
auto next(X&& x) {
  using V = std::remove_cvref_t<X>;
  if constexpr (std::same_as<V, Any>) {
    return next_any(x);
  } else if constexpr (requires { x->__next__(); }) {
    return x->__next__();
  } else if constexpr (requires { x.next(); }) {
    return x.next();
  } else if constexpr (Stepper<V>) {
    typename V::value_type out{};
    if (!x.step(out)) throw_stop_iteration();
    return out;
  } else {
    throw_type_error("'" + std::string(type_name(x).view()) + "' object is not an iterator");
    return elem_t<V>();
  }
}
template <class X, class D>
auto next(X&& x, D&& fallback) {
  using R = join_t<decltype(next(x)), D>;
  if constexpr (Stepper<std::remove_cvref_t<X>>) {
    typename std::remove_cvref_t<X>::value_type out{};
    if (x.step(out)) return cast<R>(std::move(out));
    return cast<R>(value_t<D>(std::forward<D>(fallback)));
  } else {
    try {
      return cast<R>(next(x));
    } catch (Raised& e) {
      if (!e.is<StopIteration>()) throw;
      return cast<R>(value_t<D>(std::forward<D>(fallback)));
    }
  }
}

// ---- Calling key functions, predicates, mapped functions -------------------
template <class F, class... A>
decltype(auto) call_function(F& f, A&&... args) {
  if constexpr (std::same_as<std::remove_cvref_t<F>, Any>) {
    return f.call(Any(std::forward<A>(args))...);
  } else {
    return f(std::forward<A>(args)...);
  }
}
// Is this `key=None` / `filter(None, ...)`?
template <class F>
bool is_no_function(const F& f) {
  if constexpr (std::same_as<F, NoneType>) {
    return true;
  } else if constexpr (std::same_as<F, Any> || Handle<F>) {
    return is_none(f);
  } else {
    return false;
  }
}

// Equality as containers see it: `x is y or x == y`, which matters for NaN.
template <class A, class B>
bool item_eq(const A& a, const B& b) {
  if constexpr (std::same_as<A, double> && std::same_as<B, double>) {
    return a == b || (a != a && b != b);
  } else if constexpr (std::same_as<A, Any> && std::same_as<B, Any>) {
    return is_(a, b) || eq(a, b);
  } else if constexpr (!std::same_as<A, Str> && !std::same_as<B, Str> && requires {
                         static_cast<const Object*>(a.get()) == static_cast<const Object*>(b.get());
                       }) {  // an object is found without asking its __eq__
    return static_cast<const Object*>(a.get()) == static_cast<const Object*>(b.get()) || eq(a, b);
  } else {
    return eq(a, b);
  }
}

// ---- Containers and Any --------------------------------------------------------
// A new container of another element type.  Sets keep their iteration order,
// which inserting the elements again would not.
template <class To, class From>
To convert_elements(const From& x) {
  if constexpr (requires { To::converted(x); }) {
    return To::converted(x);
  } else {
    return To::from(x);
  }
}

// AnyTraits of the mutable containers.  Inside an Any they are always the
// <Any> instantiation `Boxed`; a container nobody else refers to yet, such as
// the result of s.split(), is converted on the way in.
template <class H, class Boxed>
struct ContainerTraits {
  using Obj = typename H::object_type;
  static Any box(const H& h) {
    if constexpr (!std::same_as<H, Boxed>) {
      if (h.get() && h.get()->py_refcount() == 1) return Any(static_cast<Object*>(convert_elements<Boxed>(h).get()));
    }
    return Any(static_cast<Object*>(h.get()));
  }
  static bool is(const Any& x) { return dynamic_cast<Obj*>(x.object()) != nullptr; }
  static H unbox(const Any& x) {
    if (x.is_none()) return H();
    auto* p = dynamic_cast<Obj*>(x.object());
    if (!p && x.object() && !x.object()->py_container().empty()) {  // class Stack(list)
      const Any items = x.object()->py_contents();
      if ((p = dynamic_cast<Obj*>(items.object()))) return H(p);
    }
    if (!p) [[unlikely]] throw_expected(H::py_name, x);
    return H(p);
  }
};
// List<Str> -> List<Any>: only sound while the source has a single owner.
template <class To, class From>
To convert_fresh(const From& x) {
  if (!x.get()) return To();
  if (x.get()->py_refcount() > 1) [[unlikely]] {
    throw_type_error(std::string("internal error: aliased ") + From::py_name + " converted to another element type");
  }
  return convert_elements<To>(x);
}

// Detects a container that contains itself: repr prints [...].
class ReprGuard {
 public:
  explicit ReprGuard(const Object* x) : nested_(std::find(active().begin(), active().end(), x) != active().end()) {
    active().push_back(x);
  }
  ReprGuard(const ReprGuard&) = delete;
  ReprGuard& operator=(const ReprGuard&) = delete;
  ~ReprGuard() { active().pop_back(); }
  bool nested() const noexcept { return nested_; }

 private:
  static std::vector<const Object*>& active() {
    static thread_local std::vector<const Object*> stack;
    return stack;
  }
  bool nested_;
};

// ---- Boxing ------------------------------------------------------------------
// Inside an Any, iterators yield Any.
template <class T>
struct AnyTraits<Iter<T>> {
  static Any box(const Iter<T>& it) {
    if constexpr (std::same_as<T, Any>) {
      return Any(static_cast<Object*>(it.get()));
    } else {
      return it.get() ? Any(static_cast<Object*>(Iter<Any>(it).get())) : Any();
    }
  }
  static bool is(const Any& x) { return dynamic_cast<IterObj<Any>*>(x.object()) || dynamic_cast<IterObj<T>*>(x.object()); }
  static Iter<T> unbox(const Any& x) {
    if (auto* p = dynamic_cast<IterObj<T>*>(x.object())) return Iter<T>(p);
    if (auto* p = dynamic_cast<CursorIter<Any, Iter<T>>*>(x.object())) return p->source();
    return Iter<T>(x);
  }
};
template <class T>
struct AnyTraits<GenExp<T>> {  // sep.join(str(x) for x in xs), when sep is dynamic
  static Any box(const GenExp<T>& g) { return Any(Iter<T>(g)); }
  static bool is(const Any& x) { return AnyTraits<Iter<T>>::is(x); }
  static Iter<T> unbox(const Any& x) { return AnyTraits<Iter<T>>::unbox(x); }
};
template <class V>
  requires IsLazyView<V>
struct AnyTraits<V> {
  static Any box(const V& v) { return Any(Iter<Any>(v)); }
  static bool is(const Any&) { return false; }
};

}  // namespace py
