// Python's `copy` module.
//
// ---- What codegen emits for user classes ------------------------------------------
// Only in programs that import `copy`, in every class that is not an Enum:
//
//     py::Ref<py::Object> py_copy(py::CopyMemo* memo) override { return py::copy_object(this, memo); }
//     void py_copy_fields(const Dog& from, py::CopyMemo* memo);
//
//     void Dog::py_copy_fields(const Dog& from, py::CopyMemo* memo) {
//         Animal::py_copy_fields(from, memo);            // for each user base class
//         py::copy_field(name, from.name, memo);         // for each field declared here
//     }
//
// copy_object() makes the new object without calling __init__, as Python does.  It
// uses the class's own __copy__(self) or __deepcopy__(self, memo) when there is one.
#pragma once

#include <unordered_map>

#include "mod_collections.hpp"

namespace py {

// The copies made so far by one deepcopy(), by original.
class CopyMemo {
 public:
  template <class H>
  std::optional<H> find(const H& original) const {
    const auto it = copies_.find(static_cast<const Object*>(original.get()));
    if (it == copies_.end()) return std::nullopt;
    using X = std::remove_pointer_t<decltype(original.get())>;
    X* copy = dynamic_cast<X*>(it->second.get());
    if constexpr (std::constructible_from<H, X*>) return H(copy);
    else return H(Ref<X>(copy));
  }
  void add(const Object* original, Object* copy) { copies_.insert_or_assign(original, Ref<Object>(copy)); }

 private:
  std::unordered_map<const Object*, Ref<Object>> copies_;
};

namespace copy {

class Error : public PYRT_BASE Exception {
 public:
  Str py_type_name() override { return "Error"; }
  std::string_view py_module() override { return "copy"; }
};

namespace detail {
template <class T>
concept MutableContainer = Handle<T> && requires(const T& x) { { x.copy() } -> std::same_as<T>; x.clear(); };
template <class T>
inline constexpr bool is_tuple = false;
template <class... Ts>
inline constexpr bool is_tuple<Tuple<Ts...>> = true;
template <class T>
inline constexpr bool is_sequence = false;  // immutable, with elements to copy
template <class T>
inline constexpr bool is_sequence<VTuple<T>> = true;
template <class T>
inline constexpr bool is_sequence<FrozenSet<T>> = true;

template <class T>
T deep(const T& x, CopyMemo& memo);

// Calls f(typed handle) for a boxed container; false for other objects, also for named
// tuples, which copy themselves.
template <class F>
bool visit_container(const Any& x, F&& f) {
  const auto try_as = [&]<class H>(std::type_identity<H>) {
    if (!x.is<H>()) return false;
    f(cast<H>(x));
    return true;
  };
  if (x.object() && (x.object()->py_is_tuple() || !x.object()->py_container().empty())) return false;
  return try_as(std::type_identity<List<Any>>()) || try_as(std::type_identity<Counter<Any>>()) || try_as(std::type_identity<Dict<Any, Any>>()) ||
         try_as(std::type_identity<Set<Any>>()) || try_as(std::type_identity<VTuple<Any>>()) ||
         try_as(std::type_identity<FrozenSet<Any>>()) || try_as(std::type_identity<Deque<Any>>());
}

// Functions, ranges and enum members are never copied.
inline bool is_atomic(Object* o) { return dynamic_cast<FuncBase*>(o) || dynamic_cast<Enum*>(o); }

template <class T>
void refill(const T& copy, const T& from, CopyMemo& memo) {
  if constexpr (requires { from.items(); }) {
    for (const auto& [key, value] : from.items()) copy.set(deep(key, memo), deep(value, memo));
  } else {
    for (const auto& item : from) {
      if constexpr (requires { copy.append(item); }) copy.append(deep(item, memo));
      else copy.add(deep(item, memo));
    }
  }
}

template <class T>
T deep(const T& x, CopyMemo& memo) {
  if constexpr (std::same_as<T, Any>) {
    if (!x.is_object() || is_atomic(x.object())) return x;
    if (const auto known = memo.find(Ref<Object>(x.object()))) return *known;
    Any result;
    if (visit_container(x, [&](const auto& container) { result = deep(container, memo); })) return result;
    return x.object()->py_copy(&memo);
  } else if constexpr (is_tuple<T>) {
    return [&]<std::size_t... I>(std::index_sequence<I...>) { return T{deep(x.template at<I>(), memo)...}; }(
        std::make_index_sequence<T::size()>());
  } else if constexpr (Handle<T> && !std::same_as<T, Str>) {
    if (!x.get()) return x;
    if (const auto known = memo.find(x)) return *known;
    if constexpr (MutableContainer<T>) {
      const T result = x.copy();  // keeps the class, maxlen, default factory...
      result.clear();
      memo.add(x.get(), result.get());  // first: x may contain itself
      refill(result, x, memo);
      return result;
    } else if constexpr (is_sequence<T>) {
      List<typename T::value_type> items = List<typename T::value_type>::make();
      bool same = true;
      for (const auto& item : x) {
        items.append(deep(item, memo));
        same = same && is_(items[-1], item);
      }
      const T result = same ? x : T::make(items);
      memo.add(x.get(), result.get());
      return result;
    } else if constexpr (py::detail::is_ref<T>) {
      if (is_atomic(x.get())) return x;
      return cast<T>(x->py_copy(&memo));
    } else {
      return x;  // functions, iterators
    }
  } else {
    return x;
  }
}

}  // namespace detail

template <class T>
T copy(const T& x) {
  if constexpr (std::same_as<T, Any>) {
    if (!x.is_object() || detail::is_atomic(x.object())) return x;
    Any result;
    if (detail::visit_container(x, [&](const auto& container) { result = copy(container); })) return result;
    return x.object()->py_copy(nullptr);
  } else if constexpr (detail::MutableContainer<T>) {
    return x.get() ? x.copy() : x;
  } else if constexpr (py::detail::is_ref<T>) {
    return !x || detail::is_atomic(x.get()) ? x : cast<T>(x->py_copy(nullptr));
  } else {
    return x;
  }
}

template <class T>
T deepcopy(const T& x) {
  CopyMemo memo;
  return detail::deep(x, memo);
}

}  // namespace copy

// ---- For generated classes (see the top of this file) -----------------------------
template <class T>
void copy_field(T& to, const T& from, CopyMemo* memo) {
  to = memo ? copy::detail::deep(from, *memo) : from;
}
template <class T>
void copy_field(Inherited<T>& to, const Inherited<T>& from, CopyMemo* memo) {
  if (from.has_own()) copy_field(to.own(), from.get(), memo);
}

template <class T>
Ref<Object> copy_object(T* from, CopyMemo* memo) {
  if constexpr (requires { from->__deepcopy__(Dict<Any, Any>::make()); }) {
    if (memo) {
      const auto result = from->__deepcopy__(Dict<Any, Any>::make());
      memo->add(from, Any(result).object());
      return Ref<Object>(Any(result).object());
    }
  }
  if constexpr (requires { from->__copy__(); }) {
    if (!memo) return Ref<Object>(Any(from->__copy__()).object());
  }
  if constexpr (std::is_abstract_v<T>) {
    return {};  // never runs: every class that has objects overrides py_copy()
  } else {
    const Ref<T> result(new T());
    if (memo) memo->add(from, result.get());
    if constexpr (std::derived_from<T, BaseException>) result->args = from->args;
    result->py_copy_fields(*from, memo);
    if constexpr (requires { result->py_finished; }) result->py_finished = from->py_finished;
    return result;
  }
}

}  // namespace py
