// Bodies of builtins.hpp.
#pragma once

#include "builtins.hpp"

namespace py {

PYRT_COLD inline void throw_zip_strict(std::size_t argument, bool shorter) {
  throw_value_error("zip() argument " + std::to_string(argument + 1) + " is " + (shorter ? "shorter" : "longer") +
                    " than argument" + (argument == 1 ? " " : "s 1-") + std::to_string(argument));
}
PYRT_COLD inline void throw_sum_of_strings() { throw_type_error("sum() can't sum strings [use ''.join(seq) instead]"); }

inline Any sum_any(const Iter<Any>& items, Any start) {
  if (start.is_str()) throw_sum_of_strings();
  Any total = std::move(start);
  Any item;
  bool more = items.step(item);
  while (more) {
    if (total.is_float() && (item.is_float() || item.is_int())) {
      FloatSum sum(total.as_float());
      for (; more && (item.is_float() || item.is_int() || item.is_bool()); more = items.step(item)) {
        if (item.is_float()) {
          sum.add(item.as_float());
        } else {
          sum.add_int(to_double(item.as_int()));
        }
      }
      total = sum.result();
    } else {
      total = total + item;
      more = items.step(item);
    }
  }
  return total;
}

inline Iter<Any> reversed_any(const Any& x) {
  Object* o = x.object();
  if (auto* list = detail::object_cast<ListObj<Any>>(o)) return List<Any>(list).reversed();
  if (auto* range = detail::object_cast<RangeObj>(o)) return ReversedRange(range->value);
  if (auto* dict = detail::object_cast<DictObj<Any, Any>>(o)) return Dict<Any, Any>(dict).keys().reversed();
  if (auto* keys = detail::object_cast<DictViewObj<DictKeys<Any, Any>>>(o)) return keys->view.reversed();
  if (auto* values = detail::object_cast<DictViewObj<DictValues<Any, Any>>>(o)) return values->view.reversed();
  if (auto* pairs = detail::object_cast<DictViewObj<DictItems<Any, Any>>>(o)) return pairs->view.reversed();
  if (o && o->py_hasattr("__reversed__")) return iter_any(x.call_method("__reversed__"));
  const bool sequence = x.is_str() || detail::object_cast<VTupleObj<Any>>(o) || (o && o->py_hasattr("__getitem__"));
  if (!sequence) throw_type_error("'" + type_name_std(x) + "' object is not reversible");
  return ReversedSequence<Any>(x);
}

}  // namespace py
