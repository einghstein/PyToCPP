// dict and its views inside an Any.
#pragma once

#include "dict.hpp"
#include "set.hpp"

namespace py {

namespace detail {
template <class K, class V, class F>
bool with_dict(const Any& other, F&& f) {
  if (auto* same = object_cast<DictObj<K, V>>(other.object())) {
    f(Dict<K, V>(same));
    return true;
  }
  if constexpr (!std::same_as<Dict<K, V>, Dict<Any, Any>>) {
    if (auto* boxed = object_cast<DictObj<Any, Any>>(other.object())) {
      f(Dict<Any, Any>(boxed));
      return true;
    }
  }
  return false;
}
}  // namespace detail

template <class K, class V>
Str DictObj<K, V>::py_repr() {
  std::string out;
  append_repr(out, Dict<K, V>(this));
  return out;
}
template <class K, class V>
bool DictObj<K, V>::py_eq(const Any& other) {
  bool result = false;
  detail::with_dict<K, V>(other, [&](const auto& o) { result = eq(Dict<K, V>(this), o); });
  return result;
}
template <class K, class V>
Any DictObj<K, V>::py_getitem(const Any& key) { return Any(Dict<K, V>(this)[key]); }
template <class K, class V>
void DictObj<K, V>::py_setitem(const Any& key, const Any& value) { set(cast<K>(key), cast<V>(value)); }
template <class K, class V>
void DictObj<K, V>::py_delitem(const Any& key) { Dict<K, V>(this).del_(key); }
template <class K, class V>
Iter<Any> DictObj<K, V>::py_iter() { return Iter<Any>(Dict<K, V>(this)); }

template <class K, class V>
Any DictObj<K, V>::py_call_method(std::string_view name, const Args& args) {
  const Dict<K, V> self(this);
  const auto bind = [&](std::initializer_list<const char*> names, std::size_t required) {
    return BoundArgs(name, args, names, required);
  };
  if (name == "get") {
    const BoundArgs a = bind({"key", "default"}, 1);
    const Entry* e = find(a[0]);
    return e ? Any(e->value) : a[1];
  }
  if (name == "keys" || name == "values" || name == "items") {
    bind({}, 0);
    if (name == "keys") return self.keys();
    if (name == "values") return self.values();
    return self.items();
  }
  if (name == "pop") {
    const BoundArgs a = bind({"key", "default"}, 1);
    return a.has(1) ? Any(self.pop(a[0], a[1])) : Any(self.pop(a[0]));
  }
  if (name == "setdefault") {
    const BoundArgs a = bind({"key", "default"}, 1);
    return Any(self.setdefault(a.template get<K>(0), a.template get<V>(1)));
  }
  if (name == "popitem") {
    bind({}, 0);
    return Any(self.popitem());
  }
  if (name == "copy") {
    bind({}, 0);
    return Any(self.copy());
  }
  if (name == "update") {
    if (args.pos.size() > 1) throw_type_error("update expected at most 1 argument, got " + std::to_string(args.pos.size()));
    if (!args.pos.empty()) self.update(args.pos[0]);
    for (const auto& [key, value] : args.kw) set(to_value<K>(Any(key)), to_value<V>(value));
    return None;
  }
  if (name == "clear") {
    bind({}, 0);
    clear();
    return None;
  }
  return Object::py_call_method(name, args);
}
template <class K, class V>
bool DictObj<K, V>::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  if (op != BinOp::Or || reflected) return false;
  return detail::with_dict<K, V>(other, [&](const auto& o) { result = Dict<K, V>(this) | o; });
}
template <class K, class V>
bool DictObj<K, V>::py_ibinop(BinOp op, const Any& other, Any& result) {
  if (op != BinOp::Or) return false;
  Dict<K, V>(this).update(other);
  result = Any(static_cast<Object*>(this));
  return true;
}

template <class View>
bool DictViewObj<View>::py_eq(const Any& other) {
  if constexpr (View::is_set) {
    if (auto* o = detail::object_cast<DictViewObj>(other.object())) return eq(view, o->view);
    if (auto* s = detail::object_cast<SetObj<Any>>(other.object())) return eq(view, Set<Any>(s));
    if (auto* f = detail::object_cast<FrozenSetObj<Any>>(other.object())) return eq(view, FrozenSet<Any>(f));
  }
  return other.object() == this;
}
namespace detail {
inline bool is_items_view(const Any& x) { return x.object() && type_name(x) == Str("dict_items"); }
inline bool is_set_view(const Any& x) { return is_items_view(x) || (x.object() && type_name(x) == Str("dict_keys")); }
// view & other, visiting the items in CPython's order.
inline Set<Any> view_intersection(const Any& view, const Any& other) {
  Set<Any> out = Set<Any>::make();
  const auto pick = [&](const Any& source, const Any& in) {
    auto items = cursor(source);
    for (Any x; items.step(x);) {
      if (in.object()->py_contains(x)) out.add(x);
    }
  };
  const bool is_set = with_set(other, [](const auto&) {});
  const bool shorter = is_set ? len(view) <= len(other) : is_set_view(other) && len(view) < len(other);
  if (shorter) {
    pick(view, other);
  } else {
    pick(other, view);
  }
  return out;
}
// d1.items() ^ d2.items() starts with the pairs of d2.
inline Set<Any> items_xor(const Any& a, const Any& b) {
  Set<Any> out = Set<Any>::make();
  const auto missing = [&](const Any& source, const Any& in) {
    auto items = cursor(source);
    for (Any x; items.step(x);) {
      if (!in.object()->py_contains(x)) out.add(x);
    }
  };
  missing(b, a);
  missing(a, b);
  return out;
}
}  // namespace detail
template <class View>
bool DictViewObj<View>::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  if constexpr (View::is_set) {
    if (op != BinOp::And && op != BinOp::Or && op != BinOp::Sub && op != BinOp::Xor) return false;
    const Any self(static_cast<Object*>(this));
    if (op == BinOp::And) {
      result = Any(detail::view_intersection(self, other));
      return true;
    }
    if (op == BinOp::Xor && detail::is_items_view(self) && detail::is_items_view(other)) {
      result = Any(reflected ? detail::items_xor(other, self) : detail::items_xor(self, other));
      return true;
    }
    Set<Any> out;
    if (reflected) {
      out = Set<Any>::make(other);
    } else if constexpr (View::is_keys) {
      out = Set<Any>::make(view.dict);  // CPython builds it from the dict itself
    } else {
      out = Set<Any>::make(view);
    }
    const Any& right = reflected ? self : other;
    if (op == BinOp::Or) out.update(right);
    if (op == BinOp::Sub) out.difference_update(right);
    if (op == BinOp::Xor) out.symmetric_difference_update(right);
    result = Any(out);
    return true;
  }
  return false;
}

// f(a=1, **more) for a runtime function that takes any keyword.
inline void add_keyword(Dict<Str, Any>& named, const Any& key, const Any& value) {
  if (!key.is_str()) throw_type_error("keywords must be strings");
  if (named.contains(key.as_str())) throw_type_error("got multiple values for keyword argument '" + key.as_str().to_std() + "'");
  named.set(key.as_str(), value);
}
template <class M>
void add_keywords(Dict<Str, Any>& named, const M& more) {
  if constexpr (std::same_as<M, Any>) {
    if (!more.object() || !more.hasattr("keys")) throw_type_error("argument after ** must be a mapping, not " + type_name_std(more));
    for (const Any& key : more) add_keyword(named, key, more.getitem(key));
  } else {
    for (const auto& [key, value] : more.items()) add_keyword(named, Any(key), Any(value));
  }
}

}  // namespace py
