// list inside an Any: the Object overrides of ListObj.
#pragma once

#include "list.hpp"

namespace py {

namespace detail {
// Calls f(other) when `other` holds a list, of this element type or of Any.
template <class T, class F>
bool with_list(const Any& other, F&& f) {
  if (auto* same = object_cast<ListObj<T>>(other.object())) {
    f(List<T>(same));
    return true;
  }
  if constexpr (!std::same_as<T, Any>) {
    if (auto* boxed = object_cast<ListObj<Any>>(other.object())) {
      f(List<Any>(boxed));
      return true;
    }
  }
  return false;
}
// Inside an Any a list is a ListObj<Any>.  Should another one get there, its
// dynamic methods run on a copy that is written back: this is slow but keeps
// the compiler from generating them (and a sort) for every element type.
template <class T>
void write_back(Buffer<T>& items, const List<Any>& changed) {
  Buffer<T> out;
  out.reserve(changed.get()->items.size());
  for (const Any& x : changed.get()->items) out.push_back(cast<T>(x));
  items = std::move(out);
}
}  // namespace detail

template <class T>
Str ListObj<T>::py_repr() {
  std::string out;
  append_repr(out, List<T>(this));
  return out;
}
template <class T>
bool ListObj<T>::py_eq(const Any& other) {
  bool result = false;
  detail::with_list<T>(other, [&](const auto& o) { result = eq(List<T>(this), o); });
  return result;
}
#define PYRT_LIST_COMPARE(name)                                                                             \
  template <class T>                                                                                        \
  bool ListObj<T>::py_##name(const Any& other) {                                                            \
    bool result = false;                                                                                    \
    if (!detail::with_list<T>(other, [&](const auto& o) { result = name(List<T>(this), o); })) {            \
      return Object::py_##name(other);                                                                      \
    }                                                                                                       \
    return result;                                                                                          \
  }
PYRT_LIST_COMPARE(lt)
PYRT_LIST_COMPARE(le)
PYRT_LIST_COMPARE(gt)
PYRT_LIST_COMPARE(ge)
#undef PYRT_LIST_COMPARE
template <class T>
bool ListObj<T>::py_contains(const Any& item) { return List<T>(this).contains(item); }
template <class T>
Any ListObj<T>::py_getitem(const Any& key) {
  const List<T> self(this);
  if (key.tag() == Any::Tag::Int) [[likely]] return Any(self[Int(key.raw_i64())]);
  if (Slice* s = detail::as_slice(key)) return Any(self.slice(s->start, s->stop, s->step));
  return Any(self[detail::sequence_index(key, "list")]);
}
template <class T>
void ListObj<T>::py_setitem(const Any& key, const Any& value) {
  const List<T> self(this);
  if (Slice* s = detail::as_slice(key)) return self.set_slice(s->start, s->stop, s->step, value);
  self.set(detail::sequence_index(key, "list"), cast<T>(value));
}
template <class T>
void ListObj<T>::py_delitem(const Any& key) {
  const List<T> self(this);
  if (Slice* s = detail::as_slice(key)) return self.del_slice(s->start, s->stop, s->step);
  self.del_(detail::sequence_index(key, "list"));
}
template <class T>
Iter<Any> ListObj<T>::py_iter() { return Iter<Any>(List<T>(this)); }

template <class T>
Any ListObj<T>::py_call_method(std::string_view name, const Args& args) {
  if constexpr (!std::same_as<T, Any>) {
    const auto copy = convert_elements<List<Any>>(List<T>(this));
    const Any result = copy.get()->py_call_method(name, args);
    if (name != "index" && name != "count" && name != "copy") detail::write_back(this->items, copy);
    return result;
  } else {
  const List<T> self(this);
  const auto bind = [&](std::initializer_list<const char*> names, std::size_t required) {
    // CPython names the type for methods of exactly one argument.
    const std::string full = (names.size() == 1 && required == 1 ? "list." : "") + std::string(name);
    return BoundArgs(full, args, names, required);
  };
  if (name == "append") {
    self.append(bind({"object"}, 1).template get<T>(0));
  } else if (name == "pop") {
    const BoundArgs a = bind({"index"}, 0);
    return Any(a.has(0) ? self.pop(to_index(a[0])) : self.pop());
  } else if (name == "extend") {
    self.extend(bind({"iterable"}, 1)[0]);
  } else if (name == "insert") {
    const BoundArgs a = bind({"index", "object"}, 2);
    self.insert(to_index(a[0]), a.template get<T>(1));
  } else if (name == "remove") {
    self.remove(bind({"value"}, 1)[0]);
  } else if (name == "index") {
    const BoundArgs a = bind({"value", "start", "stop"}, 1);
    return self.index(a[0], a[1], a[2]);
  } else if (name == "count") {
    return self.count(bind({"value"}, 1)[0]);
  } else if (name == "reverse") {
    bind({}, 0);
    self.reverse();
  } else if (name == "clear") {
    bind({}, 0);
    self.clear();
  } else if (name == "copy") {
    bind({}, 0);
    return Any(self.copy());
  } else if (name == "sort") {
    if (!args.pos.empty()) throw_type_error("sort() takes no positional arguments");
    const BoundArgs a = bind({"key", "reverse"}, 0);
    self.sort(a[0], a.has(1) && truthy(a[1]));
  } else {
    return Object::py_call_method(name, args);
  }
  return None;
  }
}
template <class T>
bool ListObj<T>::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  if constexpr (!std::same_as<T, Any>) {
    return convert_elements<List<Any>>(List<T>(this)).get()->py_binop(op, other, reflected, result);
  } else {
  const List<T> self(this);
  if (op == BinOp::Mul && (other.is_int() || other.is_bool())) {
    result = self * other.as_int();
    return true;
  }
  if (op != BinOp::Add || reflected) return false;
  if (detail::with_list<T>(other, [&](const auto& o) { result = self + o; })) return true;
  if (other.object()) return false;
  throw_type_error("can only concatenate list (not \"" + type_name_std(other) + "\") to list");
  }
}
template <class T>
bool ListObj<T>::py_ibinop(BinOp op, const Any& other, Any& result) {
  if constexpr (!std::same_as<T, Any>) {
    const auto copy = convert_elements<List<Any>>(List<T>(this));
    if (!copy.get()->py_ibinop(op, other, result)) return false;
    detail::write_back(this->items, copy);
  } else {
    List<T> self(this);
    if (op == BinOp::Add) {
      self += other;
    } else if (op == BinOp::Mul && (other.is_int() || other.is_bool())) {
      self *= other.as_int();
    } else {
      return false;
    }
  }
  result = Any(static_cast<Object*>(this));
  return true;
}

}  // namespace py
