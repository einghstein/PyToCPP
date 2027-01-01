// Weak references: a table from objects to what wants to know of their death.
//
// An object does not know that it is watched: py_decref() asks detail::weak_refs_exist, one
// flag for the whole program, before it deletes anything.  The callbacks run while the
// object is whole, but references to it already say None, as in CPython.
#pragma once

#include <unordered_map>
#include <vector>

#include "io.hpp"
#include "main.hpp"

namespace py::_weakref {

class RefObj;
struct Watch {
  RefObj* ref;      // nullptr for watch()
  Any callback;
};
inline std::unordered_map<Object*, std::vector<Watch>> watched;

class RefObj final : public Object {
 public:
  Object* target;
  Any callback;
  Int hashed = -1;  // remembered: a reference can still be looked up when its object is gone

  RefObj(Object* o, Any f) : target(o), callback(std::move(f)) {}
  ~RefObj() override {
    if (!target) return;
    const auto it = watched.find(target);
    if (it == watched.end()) return;
    std::erase_if(it->second, [&](const Watch& w) { return w.ref == this; });
    if (it->second.empty()) watched.erase(it);
  }
  Any get() const { return target ? Any(Ref<Object>(target)) : Any(); }

  Str py_type_name() override { return "ReferenceType"; }
  std::string_view py_module() override { return "weakref"; }
  Any py_call(const Args& args) override {
    if (!args.pos.empty() || !args.kw.empty()) throw_type_error("weakref() takes no arguments");
    return get();
  }
  bool py_hasattr(std::string_view name) override { return name == "__call__" || name == "__callback__"; }
  Any py_getattr(std::string_view name) override {
    if (name == "__callback__") return target ? callback : Any();
    return Object::py_getattr(name);
  }
  bool py_eq(const Any& other) override {
    const auto* r = other.is_object() ? dynamic_cast<const RefObj*>(other.object()) : nullptr;
    if (!r) return false;
    if (!target || !r->target) return r == this;
    return target == r->target || eq(get(), r->get());
  }
  Int py_hash() override {
    if (hashed == Int(-1)) {
      if (!target) throw_type_error("weak object has gone away");
      hashed = hash(get());
    }
    return hashed;
  }
  Str py_repr() override {
    char text[64];
    if (!target) {
      std::snprintf(text, sizeof text, "<weakref at 0x%012llx; dead>", static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(this)));
      return text;
    }
    std::snprintf(text, sizeof text, "<weakref at 0x%012llx; to '", static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(this)));
    std::string shown = text;
    const std::string module(target->py_module());
    if (module != "builtins") shown += module + ".";
    shown += target->py_type_qualname().view();
    std::snprintf(text, sizeof text, "' at 0x%012llx>", static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(target)));
    return shown + text;
  }
};

inline void object_dies(Object* o) {
  const auto it = watched.find(o);
  if (it == watched.end()) return;
  std::vector<Watch> all = std::move(it->second);
  watched.erase(it);
  std::vector<std::pair<Any, Ref<Object>>> calls;
  for (auto w = all.rbegin(); w != all.rend(); ++w) {       // the newest first
    if (w->ref) w->ref->target = nullptr;
    if (!w->callback.is_none()) calls.emplace_back(w->callback, Ref<Object>(w->ref));
  }
  for (auto& [callback, ref] : calls) {
    try {
      if (ref) callback.call(ref);
      else callback.call();
    } catch (const Raised& error) {                           // as CPython: reported, then forgotten
      std::string text = "Exception ignored in: " + repr(callback).to_std() + "\n";
      py::detail::append_traceback(text, *error.exc());
      write_err(text);
    }
  }
}

inline Object* target_of(const Any& x) {
  Object* o = x.is_object() ? x.object() : nullptr;
  const std::string name = type_name(x).to_std();
  if (!o || name == "list" || name == "dict" || name == "tuple" || name == "range" || name == "bytes" || name == "bytearray")
    throw_type_error("cannot create weak reference to '" + name + "' object");
  // A function or class mentioned as a value is an object of its own here, which is gone at once.
  if (name == "function" || name == "method" || name == "type")
    throw_error<NotImplementedError>("PyToCPP: weak references to functions and classes are not supported");
  py::detail::weak_refs_exist = true;
  py::detail::object_dies = &object_dies;
  return o;
}

template <class T>
class ref {
 public:
  using value_type = T;
  using object_type = RefObj;
  using py_value_tag = void;
  static constexpr const char* py_name = "ReferenceType";

  ref() noexcept = default;
  ref(NoneType) noexcept {}
  explicit ref(RefObj* p) noexcept : p_(p) {}
  template <class U>
    requires(!std::same_as<U, T>)
  ref(const ref<U>& other) noexcept : p_(other.get()) {}
  static ref make(const T& object, const Any& callback = None) {
    Object* o = target_of(Any(object));
    auto& all = watched[o];
    if (callback.is_none())
      for (const Watch& w : all)
        if (w.ref && w.callback.is_none()) return ref(w.ref);
    ref made(new RefObj(o, callback));
    all.push_back({made.get(), callback});
    return made;
  }
  RefObj* get() const noexcept { return p_.get(); }
  T __call__() const {
    if (!p_) throw_type_error("'NoneType' object is not callable");
    return p_->target ? cast<T>(p_->get()) : T();
  }

 private:
  Ref<RefObj> p_;
};

inline Int getweakrefcount(const Any& x) {
  const auto it = x.is_object() ? watched.find(x.object()) : watched.end();
  return it == watched.end() ? 0 : std::ranges::count_if(it->second, [](const Watch& w) { return w.ref != nullptr; });
}
inline List<Any> getweakrefs(const Any& x) {
  List<Any> found = List<Any>::make();
  if (const auto it = x.is_object() ? watched.find(x.object()) : watched.end(); it != watched.end())
    for (const Watch& w : it->second)
      if (w.ref) found.append(Any(Ref<Object>(w.ref)));
  return found;
}
inline void watch(const Any& x, const Any& callback) { watched[target_of(x)].push_back({nullptr, callback}); }

// ---- atexit ----
inline Any exit_callback;
inline void at_exit(const Any& callback) {
  exit_callback = callback;
  py::detail::exit_calls = [] {
    try {
      exit_callback.call();
    } catch (const Raised& error) {
      report_uncaught(error);
    }
  };
}

}  // namespace py::_weakref
