// Python's `operator` module: function objects for every static type.
//
// Codegen normally replaces these functions by the expression they stand for (see
// operator.pyi); what is left here serves calls with arguments known only at run
// time, and use as dynamic values.
#pragma once

#include "pyrt.hpp"

namespace py::operator_ {

#define X(name, expression)                          \
  inline constexpr struct name##_function {          \
    template <class A, class B>                      \
    auto operator()(const A& a, const B& b) const {  \
      return expression;                             \
    }                                                \
  } name;
X(add, py::add(a, b))
X(sub, py::sub(a, b))
X(mul, py::mul(a, b))
X(truediv, py::truediv(a, b))
X(floordiv, py::floordiv(a, b))
X(mod, py::mod(a, b))
X(pow, pow_(a, b))
X(matmul, py::matmul(a, b))
X(and__, bit_and(a, b))
X(or__, bit_or(a, b))
X(xor__, bit_xor(a, b))
X(lshift, py::lshift(a, b))
X(rshift, py::rshift(a, b))
X(concat, py::add(a, b))
X(getitem, py::index(a, b))
X(eq, py::eq(a, b))
X(ne, py::ne(a, b))
X(lt, py::lt(a, b))
X(le, py::le(a, b))
X(gt, py::gt(a, b))
X(ge, py::ge(a, b))
X(is_, py::is_(a, b))
X(is_not, !py::is_(a, b))
X(contains, py::contains(a, b))
#undef X
// names.py: `and_`, `or_` and `xor` are written and__, or__ and xor_ in C++.
inline constexpr const auto& xor_ = xor__;
inline constexpr const auto& and_ = and__;
inline constexpr const auto& or_ = or__;

#define X(name, expression)              \
  inline constexpr struct name##_function { \
    template <class A>                   \
    auto operator()(const A& a) const {  \
      return expression;                 \
    }                                    \
  } name;
X(neg, py::neg(a))
X(pos, py::pos(a))
X(invert, py::invert(a))
X(inv, py::invert(a))
X(abs, abs_(a))
X(not_, !truthy(a))
X(truth, truthy(a))
X(index, to_index(Any(a)))
#undef X
inline constexpr const auto& not__ = not_;

inline void setitem(const Any& a, const Any& key, const Any& value) { a.setitem(key, value); }
inline void delitem(const Any& a, const Any& key) { a.delitem(key); }

template <class Items>
Int countOf(const Items& items, const Any& wanted) {
  Int n = 0;
  for (const auto& item : items) n += py::eq(item, wanted) ? 1 : 0;
  return n;
}
template <class Items>
Int indexOf(const Items& items, const Any& wanted) {
  Int i = 0;
  for (const auto& item : items) {
    if (py::eq(item, wanted)) return i;
    i += 1;
  }
  throw_error<ValueError>("sequence.index(x): x not in sequence");
}

namespace detail {
// f(x) = get(x, keys[0]), or a tuple of them when there are several keys.
template <class Get>
Func<Any(Any)> getter(std::vector<Any> keys, Get get) {
  return [keys = std::move(keys), get](Any x) -> Any {
    if (keys.size() == 1) return get(x, keys[0]);
    std::vector<Any> values;
    for (const Any& key : keys) values.push_back(get(x, key));
    return VTuple<Any>::from(std::move(values));
  };
}
inline Any get_item(const Any& x, const Any& key) { return x.getitem(key); }
inline Any get_attribute(const Any& x, const Any& path) {
  Any value = x;
  for (const auto& name : cast<Str>(path).split(".")) value = value.getattr(name.view());
  return value;
}
}  // namespace detail

template <class... A>
Func<Any(Any)> itemgetter(const A&... items) { return detail::getter({Any(items)...}, detail::get_item); }
template <class... A>
Func<Any(Any)> attrgetter(const A&... names) { return detail::getter({Any(names)...}, detail::get_attribute); }
template <class Items>
Func<Any(Any)> itemgetter_star(const Items& items) {
  std::vector<Any> keys;
  for (const auto& item : items) keys.push_back(item);
  return detail::getter(std::move(keys), detail::get_item);
}
template <class... A>
Func<Any(Any)> methodcaller(const Str& name, const A&... args) {
  return [name, call = Args::of(args...)](Any x) -> Any { return x.call_method_args(name.view(), call); };
}

}  // namespace py::operator_
