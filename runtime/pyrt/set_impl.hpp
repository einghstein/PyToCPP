// set and frozenset inside an Any.
#pragma once

#include "set.hpp"

namespace py {

namespace detail {
template <class T, bool Frozen>
auto set_handle(SetObjBase<T, Frozen>* p) {
  if constexpr (Frozen) {
    return FrozenSet<T>(p);
  } else {
    return Set<T>(p);
  }
}
template <class S>
auto boxed_set(const S& s) {
  using Boxed = std::conditional_t<std::same_as<S, FrozenSet<typename S::value_type>>, FrozenSet<Any>, Set<Any>>;
  return convert_elements<Boxed>(s);
}
template <class T>
void write_back(SetTable<T>& table, const Set<Any>& changed) {
  SetTable<T> out;
  auto items = cursor(changed);
  for (Any x; items.step(x);) out.add(cast<T>(x));
  table = std::move(out);
}
// Calls f(other) when `other` holds a set or frozenset.
template <class F>
bool with_set(const Any& other, F&& f) {
  if (auto* s = object_cast<SetObj<Any>>(other.object())) {
    f(Set<Any>(s));
    return true;
  }
  if (auto* s = object_cast<FrozenSetObj<Any>>(other.object())) {
    f(FrozenSet<Any>(s));
    return true;
  }
  return false;
}
}  // namespace detail

template <class T, bool Frozen>
Str SetObjBase<T, Frozen>::py_repr() {
  std::string out;
  append_repr(out, detail::set_handle(this));
  return out;
}
template <class T, bool Frozen>
Int SetObjBase<T, Frozen>::py_hash() { return hash_raw(detail::set_handle(this)); }
template <class T, bool Frozen>
bool SetObjBase<T, Frozen>::py_eq(const Any& other) {
  bool result = false;
  if (detail::with_set(other, [&](const auto& o) { result = eq(detail::set_handle(this), o); })) return result;
  auto* same = detail::object_cast<SetObjBase>(other.object());
  return same && eq(detail::set_handle(this), detail::set_handle(same));
}
#define PYRT_SET_COMPARE(name)                                                                              \
  template <class T, bool Frozen>                                                                           \
  bool SetObjBase<T, Frozen>::py_##name(const Any& other) {                                                 \
    bool result = false;                                                                                    \
    if (!detail::with_set(other, [&](const auto& o) { result = name(detail::set_handle(this), o); })) {     \
      return Object::py_##name(other);                                                                      \
    }                                                                                                       \
    return result;                                                                                          \
  }
PYRT_SET_COMPARE(lt)
PYRT_SET_COMPARE(le)
PYRT_SET_COMPARE(gt)
PYRT_SET_COMPARE(ge)
#undef PYRT_SET_COMPARE
template <class T, bool Frozen>
Iter<Any> SetObjBase<T, Frozen>::py_iter() { return Iter<Any>(detail::set_handle(this)); }

template <class T, bool Frozen>
Any SetObjBase<T, Frozen>::py_call_method(std::string_view name, const Args& args) {
  if constexpr (!std::same_as<T, Any>) {  // see detail::write_back in list_impl.hpp
    const auto copy = detail::boxed_set(detail::set_handle(this));
    const Any result = copy.get()->py_call_method(name, args);
    if constexpr (!Frozen) detail::write_back(this->table, copy);
    return result;
  } else {
  const auto self = detail::set_handle(this);
  const auto one = [&] { return BoundArgs(name, args, {"other"}, 1)[0]; };
  const auto none = [&] { BoundArgs(name, args, {}, 0); };
  if (!args.kw.empty()) throw_type_error(std::string(name) + "() takes no keyword arguments");
  if (name == "union") return Any(self.union_star(args.pos));
  if (name == "intersection") return Any(self.intersection_star(args.pos));
  if (name == "difference") return Any(self.difference_star(args.pos));
  if (name == "symmetric_difference") return Any(self.symmetric_difference(one()));
  if (name == "issubset") return self.issubset(Set<Any>::make(one()));
  if (name == "issuperset") return self.issuperset(Set<Any>::make(one()));
  if (name == "isdisjoint") return self.isdisjoint(one());
  if (name == "copy") {
    none();
    return Any(self.copy());
  }
  if constexpr (!Frozen) {
    bool known = true;
    if (name == "add") {
      self.add(cast<T>(one()));
    } else if (name == "remove") {
      self.remove(one());
    } else if (name == "discard") {
      self.discard(one());
    } else if (name == "update") {
      self.update_star(args.pos);
    } else if (name == "intersection_update") {
      self.intersection_update_star(args.pos);
    } else if (name == "difference_update") {
      self.difference_update_star(args.pos);
    } else if (name == "symmetric_difference_update") {
      self.symmetric_difference_update(one());
    } else if (name == "pop") {
      none();
      return Any(self.pop());
    } else if (name == "clear") {
      none();
      self.clear();
    } else {
      known = false;
    }
    if (known) return None;
  }
  return Object::py_call_method(name, args);
  }
}
template <class T, bool Frozen>
bool SetObjBase<T, Frozen>::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  if constexpr (!std::same_as<T, Any>) {
    return detail::boxed_set(detail::set_handle(this)).get()->py_binop(op, other, reflected, result);
  } else {
  if (reflected) return false;
  const auto self = detail::set_handle(this);
  bool known = true;
  const bool is_set = detail::with_set(other, [&](const auto& o) {
    switch (op) {
      case BinOp::Or: result = Any(self | o); break;
      case BinOp::And: result = Any(self & o); break;
      case BinOp::Sub: result = Any(self - o); break;
      case BinOp::Xor: result = Any(self ^ o); break;
      default: known = false;
    }
  });
  return is_set && known;
  }
}
template <class T, bool Frozen>
bool SetObjBase<T, Frozen>::py_ibinop(BinOp op, const Any& other, Any& result) {
  if constexpr (Frozen) {
    return false;
  } else if constexpr (!std::same_as<T, Any>) {
    const auto copy = detail::boxed_set(detail::set_handle(this));
    if (!copy.get()->py_ibinop(op, other, result)) return false;
    detail::write_back(this->table, copy);
    result = Any(static_cast<Object*>(this));
    return true;
  } else {
    Set<T> self(this);
    bool known = true;
    const bool is_set = detail::with_set(other, [&](const auto& o) {
      switch (op) {
        case BinOp::Or: self |= o; break;
        case BinOp::And: self &= o; break;
        case BinOp::Sub: self -= o; break;
        case BinOp::Xor: self ^= o; break;
        default: known = false;
      }
    });
    if (!is_set || !known) return false;
    result = Any(static_cast<Object*>(this));
    return true;
  }
}

}  // namespace py
