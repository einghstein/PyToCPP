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

namespace detail {
// The index in x[i]; TypeError "list indices must be integers or slices, not str".
inline Int sequence_index(const Any& key, const char* type) {
  if (key.is_int() || key.is_bool()) return key.as_int();
  if (Object* o = key.object(); o && o->py_hasattr("__index__")) return to_index(key);
  throw_type_error(std::string(type) + " indices must be integers or slices, not " + type_name_std(key));
}
inline Slice* as_slice(const Any& key) { return object_cast<Slice>(key.object()); }
}  // namespace detail

}  // namespace py
