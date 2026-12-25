// Python's types.SimpleNamespace, and argparse.Namespace: objects whose attributes are a
// dictionary.  Nothing is known about them before the program runs, so the translator reads
// and writes them by name (py_getattr, py_setattr).
#pragma once

#include "mod_copy.hpp"

namespace py {
namespace detail {
class NamespaceBase : public Object {
 public:
  NamespaceBase() : attributes_(Dict<Str, Any>::make()) {}
  explicit NamespaceBase(const Dict<Str, Any>& attributes) : attributes_(attributes) {}

  bool py_hasattr(std::string_view name) override { return attributes_.contains(Str(name)); }
  Any py_getattr(std::string_view name) override {
    if (const auto* e = attributes_.get()->find(Str(name))) return e->value;
    throw_error<AttributeError>(("'" + shown() + "' object has no attribute '" + std::string(name) + "'").c_str());
  }
  void py_setattr(std::string_view name, const Any& value) override { attributes_.get()->py_setitem(Str(name), value); }
  bool py_var(std::size_t index, Str& name, Any& value) override {
    const auto* all = attributes_.get();
    for (std::size_t i = all->first(); i < all->last(); ++i) {
      const auto& e = all->entries()[i];
      if (!e.live() || index-- > 0) continue;
      name = e.key;
      value = e.value;
      return true;
    }
    return false;
  }
  Int py_hash() override { throw_type_error("unhashable type: '" + shown() + "'"); }

 protected:
  Dict<Str, Any> attributes_;
  virtual std::string shown() { return py_type_name().to_std(); }  // the class in messages
  void copy_attributes(const NamespaceBase& from, CopyMemo* memo) {
    if (memo) copy_field(attributes_, from.attributes_, memo);
    else attributes_ = from.attributes_.copy();
  }
  template <class T>
  bool same_as(const Any& other) const {
    const auto* o = dynamic_cast<const T*>(other.object());
    return o && eq(attributes_, o->attributes_);
  }
};
}  // namespace detail

namespace types {
class SimpleNamespace final : public py::detail::NamespaceBase {
 public:
  using NamespaceBase::NamespaceBase;
  Str py_type_name() override { return "SimpleNamespace"; }
  std::string_view py_module() override { return "types"; }
  bool py_eq(const Any& other) override { return same_as<SimpleNamespace>(other); }
  Str py_repr() override {
    const ReprGuard guard(this);
    if (guard.nested()) return "namespace(...)";
    std::string out;
    for (const auto& [name, value] : attributes_.items()) {
      out += (out.empty() ? "" : ", ") + name.to_std() + "=";
      append_repr(out, value);
    }
    return "namespace(" + out + ")";
  }
  Ref<Object> py_copy(CopyMemo* memo) override { return copy_object(this, memo); }
  void py_copy_fields(const SimpleNamespace& from, CopyMemo* memo) { copy_attributes(from, memo); }

 private:
  std::string shown() override { return "types.SimpleNamespace"; }
};
}  // namespace types

namespace _argparse {
class Namespace final : public py::detail::NamespaceBase {
 public:
  using NamespaceBase::NamespaceBase;
  Str py_type_name() override { return "Namespace"; }
  std::string_view py_module() override { return "argparse"; }
  bool py_eq(const Any& other) override { return same_as<Namespace>(other); }
  bool py_contains(const Any& name) override { return attributes_.contains(name); }
  Str py_repr() override {
    std::string out, odd;
    for (const auto& [name, value] : attributes_.items()) {
      if (name.isidentifier()) {
        out += (out.empty() ? "" : ", ") + name.to_std() + "=";
        append_repr(out, value);
      } else {  // written as **{'other-name': 1}
        odd += odd.empty() ? "" : ", ";
        append_repr(odd, name);
        odd += ": ";
        append_repr(odd, value);
      }
    }
    if (!odd.empty()) out += (out.empty() ? "**{" : ", **{") + odd + "}";
    return "Namespace(" + out + ")";
  }
  Ref<Object> py_copy(CopyMemo* memo) override { return copy_object(this, memo); }
  void py_copy_fields(const Namespace& from, CopyMemo* memo) { copy_attributes(from, memo); }
};
}  // namespace _argparse
}  // namespace py
