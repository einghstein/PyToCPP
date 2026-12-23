// Bodies of range.hpp.
#pragma once

#include "range.hpp"
#include "tuple.hpp"

namespace py {

inline Str repr(const Range& r) {
  std::string out = "range(";
  append_int(out, r.start());
  out += ", ";
  append_int(out, r.stop());
  if (r.step() != Int(1)) {
    out += ", ";
    append_int(out, r.step());
  }
  return out + ")";
}
inline Int hash(const Range& r) {
  const Int n = r.size();
  if (n == Int(0)) return hash_raw(Tuple<Int, NoneType, NoneType>(n, None, None));
  if (n == Int(1)) return hash_raw(Tuple<Int, Int, NoneType>(n, r.start(), None));
  return hash_raw(Tuple<Int, Int, Int>(n, r.start(), r.step()));
}

inline Str RangeObj::py_type_name() { return "range"; }
inline Str RangeObj::py_repr() { return repr(value); }
inline bool RangeObj::py_bool() { return !value.empty(); }
inline Int RangeObj::py_len() { return value.size(); }
inline Int RangeObj::py_hash() { return hash(value); }
inline bool RangeObj::py_eq(const Any& other) {
  auto* r = detail::object_cast<RangeObj>(other.object());
  return r && value == r->value;
}
inline bool RangeObj::py_contains(const Any& item) {
  return item.is_int() || item.is_bool() ? value.contains(item.as_int()) : value.contains_item(item);
}
inline Any RangeObj::py_getitem(const Any& key) {
  if (Slice* s = detail::as_slice(key)) return value.slice(s->start, s->stop, s->step);
  return value[detail::sequence_index(key, "range")];
}
inline Iter<Any> RangeObj::py_iter() { return Iter<Any>(value); }
inline Any RangeObj::py_call_method(std::string_view name, const Args& args) {
  if (name == "count") return py_contains(BoundArgs("count", args, {"value"}, 1)[0]) ? 1 : 0;
  if (name == "index") {
    const Any x = BoundArgs("index", args, {"value"}, 1)[0];
    return x.is_int() ? value.index(x.as_int()) : value.index(x);
  }
  return Object::py_call_method(name, args);
}
inline Any RangeObj::py_getattr(std::string_view name) {
  if (name == "start") return value.start();
  if (name == "stop") return value.stop();
  if (name == "step") return value.step();
  return Object::py_getattr(name);
}

}  // namespace py
