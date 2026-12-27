// Bodies of iter.hpp, and helpers of the containers' Object overrides.
#pragma once

#include "iter.hpp"

namespace py {

PYRT_COLD inline void throw_none_attr(const char* method) { throw_attribute_error("NoneType", method); }
PYRT_COLD inline void throw_none_item(const char* what) { throw_type_error(std::string("'NoneType' object ") + what); }
PYRT_COLD inline void throw_none_len() { throw_type_error("object of type 'NoneType' has no len()"); }
PYRT_COLD inline void throw_unhashable(const char* type) { throw_type_error(std::string("unhashable type: '") + type + "'"); }
PYRT_COLD inline void throw_changed_size(const char* message) { throw_error<RuntimeError>(message); }

template <class T>
bool IterObj<T>::py_send(const Any&, T&) { throw_attribute_error("iterator", "send"); }
template <class T>
bool IterObj<T>::py_throw(std::exception_ptr error, T&) { std::rethrow_exception(error); }
template <class T>
Str IterObj<T>::py_type_name() { return "generator"; }
template <class T>
Iter<Any> IterObj<T>::py_iter() {
  if constexpr (std::same_as<T, Any>) {
    return Iter<Any>(this);
  } else {
    return Iter<Any>(Iter<T>(this));
  }
}
template <class T>
Any IterObj<T>::py_next() { return Any(Iter<T>(this).next()); }
template <class T>
Any IterObj<T>::py_call_method(std::string_view name, const Args& args) {
  const Iter<T> self(this);
  if (name == "send") return Any(self.send(BoundArgs("send", args, {"value"}, 1)[0]));
  if (name == "close") {
    BoundArgs("close", args, {}, 0);
    self.close();
    return None;
  }
  if (name == "throw") {
    const BoundArgs a("throw", args, {"value"}, 1);
    return Any(self.throw_(a.get<Ref<BaseException>>(0)));
  }
  return Object::py_call_method(name, args);
}

inline Iter<Any> iter_object(Object* x) { return x->py_iter(); }
inline Iter<Any> iter_any(const Any& x) {
  if (Object* o = x.object()) return o->py_iter();
  if (x.is_str()) return Iter<Any>(x.as_str());
  throw_type_error("'" + type_name_std(x) + "' object is not iterable");
}
inline Any next_any(const Any& x) {
  if (Object* o = x.object()) return o->py_next();
  throw_type_error("'" + type_name_std(x) + "' object is not an iterator");
}

// The arguments of max(a, *more).  Just one is what max() goes through, as in max([1, 2]).
template <class T>
List<T> _several_args(const List<T>& args, const Str& name) {
  if (args.size() == 0) throw_type_error(std::string(name.view()) + " expected at least 1 argument, got 0");
  if (args.size() > 1) return args;
  if constexpr (std::same_as<T, Any> || std::same_as<T, Str>) {
    List<T> items = List<T>::make();
    if constexpr (std::same_as<T, Str>) {
      for (const Str& c : args[0]) items.append(c);
    } else {
      for (const Any& x : iter_any(args[0])) items.append(x);
    }
    return items;
  } else {
    iter_any(Any(args[0]));                                   // TypeError: 'int' object is not iterable
    throw_error<NotImplementedError>(std::string(name.view()) + "(*x) where x holds a single collection is not supported");
  }
}

namespace detail {
// The index in x[i]; TypeError "list indices must be integers or slices, not str".
inline Int sequence_index(const Any& key, const char* type) {
  if (key.is_int() || key.is_bool()) return key.as_int();
  Int index;
  if (Object* o = key.object(); o && o->py_index(index)) return index;
  throw_type_error(std::string(type) + " indices must be integers or slices, not " + type_name_std(key));
}
inline Slice* as_slice(const Any& key) { return object_cast<Slice>(key.object()); }
}  // namespace detail

// ---- functions with @contextmanager --------------------------------------------------------
template <class T>
T enter_context(const Iter<T>& generator) {
  T value{};
  if (!generator.step(value)) throw_error<RuntimeError>("generator didn't yield");
  return value;
}
// Leaves the generator; true when it swallowed the exception.
namespace detail {
inline Ref<BaseException> as_exception(const Any& e);
}
template <class T>
T Iter<T>::throw_(const Any& error) const {
  if (!dynamic_cast<BaseException*>(error.object()) && !(error.object() && error.object()->py_class()))
    throw_type_error("exceptions must be classes or instances deriving from BaseException, not " + type_name_std(error));
  return throw_(detail::as_exception(error));
}
template <class T>
bool exit_context(const Iter<T>& generator, const Any& exc) {
  if (is_none(exc)) {
    T value{};
    if (generator.step(value)) throw_error<RuntimeError>("generator didn't stop");
    return false;
  }
  try {
    generator.throw_(cast<Ref<BaseException>>(exc));
  } catch (const Raised& error) {
    if (error.is<StopIteration>()) return error.exc().get() != exc.object();
    if (error.exc().get() == exc.object()) return false;
    // A StopIteration leaves the generator as the cause of a RuntimeError.
    if (error.is<RuntimeError>() && error.exc()->__cause__.get() == exc.object()) return false;
    throw;
  }
  throw_error<RuntimeError>("generator didn't stop after throw()");
}
namespace detail {
template <class T>
class ContextManager final : public Object {
 public:
  explicit ContextManager(Iter<T> generator) : generator_(std::move(generator)) {}
  Str py_type_name() override { return "_GeneratorContextManager"; }
  std::string_view py_module() override { return "contextlib"; }
  Any py_enter() override { return enter_context(generator_); }
  bool py_exit(const Any&, const Any& exc, const Any&) override { return exit_context(generator_, exc); }

 private:
  Iter<T> generator_;
};
}  // namespace detail
// What such a function gives where it is not called by a `with` statement itself.
template <class T>
Any context_manager(const Iter<T>& generator) {
  return Any(new detail::ContextManager<T>(generator));
}

}  // namespace py
