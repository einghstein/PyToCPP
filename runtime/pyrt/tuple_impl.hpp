// tuple inside an Any: the Object overrides of VTupleObj.
#pragma once

#include "tuple.hpp"

namespace py {

template <class T>
Str VTupleObj<T>::py_repr() {
  std::string out;
  append_repr(out, VTuple<T>(this));
  return out;
}
template <class T>
Int VTupleObj<T>::py_hash() { return hash_raw(VTuple<T>(this)); }
template <class T>
bool VTupleObj<T>::py_eq(const Any& other) {
  auto* o = detail::object_cast<VTupleObj<Any>>(other.object());
  return o && eq(VTuple<T>(this), VTuple<Any>(o));
}
#define PYRT_TUPLE_COMPARE(name)                                        \
  template <class T>                                                    \
  bool VTupleObj<T>::py_##name(const Any& other) {                      \
    auto* o = detail::object_cast<VTupleObj<Any>>(other.object());      \
    if (!o) return Object::py_##name(other);                            \
    return name(VTuple<T>(this), VTuple<Any>(o));                       \
  }
PYRT_TUPLE_COMPARE(lt)
PYRT_TUPLE_COMPARE(le)
PYRT_TUPLE_COMPARE(gt)
PYRT_TUPLE_COMPARE(ge)
#undef PYRT_TUPLE_COMPARE
template <class T>
bool VTupleObj<T>::py_contains(const Any& item) { return VTuple<T>(this).contains(item); }
template <class T>
Any VTupleObj<T>::py_getitem(const Any& key) {
  const VTuple<T> self(this);
  if (Slice* s = detail::as_slice(key)) return Any(self.slice(s->start, s->stop, s->step));
  return Any(self[detail::sequence_index(key, "tuple")]);
}
template <class T>
Iter<Any> VTupleObj<T>::py_iter() { return Iter<Any>(VTuple<T>(this)); }
template <class T>
Any VTupleObj<T>::py_call_method(std::string_view name, const Args& args) {
  const VTuple<T> self(this);
  if (name == "count") return self.count(BoundArgs(name, args, {"value"}, 1)[0]);
  if (name == "index") {
    const BoundArgs a(name, args, {"value", "start", "stop"}, 1);
    return self.index(a[0], a[1], a[2]);
  }
  return Object::py_call_method(name, args);
}
template <class T>
bool VTupleObj<T>::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  const VTuple<T> self(this);
  if (op == BinOp::Mul && (other.is_int() || other.is_bool())) {
    result = self * other.as_int();
    return true;
  }
  if (op != BinOp::Add || reflected) return false;
  if (auto* o = detail::object_cast<VTupleObj<Any>>(other.object())) {
    result = self + VTuple<Any>(o);
    return true;
  }
  if (other.object()) return false;
  throw_type_error("can only concatenate tuple (not \"" + type_name_std(other) + "\") to tuple");
}

}  // namespace py
