// Python's dataclasses.Field, as far as the translator knows a field: fields(x) makes them.
#pragma once

#include "object.hpp"

namespace py::dataclasses {
class Field final : public Object {
 public:
  // No type: the module has no `from __future__ import annotations`, so Python gives the class
  // itself and not its name.
  Field(Str name, Str type, bool init, bool repr, bool compare, bool kw_only)
      : name_(std::move(name)), type_(std::move(type)), init_(init), repr_(repr), compare_(compare), kw_only_(kw_only) {}

  Str name() const { return name_; }
  Str type() const {
    if (!is_none(type_)) return type_;
    throw_error<NotImplementedError>("Field.type needs 'from __future__ import annotations' in the module of the class");
  }
  bool init() const { return init_; }
  bool repr() const { return repr_; }
  bool compare() const { return compare_; }
  bool kw_only() const { return kw_only_; }

  Str py_type_name() override { return "Field"; }
  std::string_view py_module() override { return "dataclasses"; }
  Str py_repr() override { throw_error<NotImplementedError>("repr() of a dataclass field is not supported"); }
  bool py_hasattr(std::string_view name) override {
    return name == "name" || name == "type" || name == "init" || name == "repr" || name == "compare" ||
           name == "kw_only" || Object::py_hasattr(name);
  }
  Any py_getattr(std::string_view name) override {
    if (name == "name") return name_;
    if (name == "type") return type();
    if (name == "init") return init_;
    if (name == "repr") return repr_;
    if (name == "compare") return compare_;
    if (name == "kw_only") return kw_only_;
    return Object::py_getattr(name);
  }

 private:
  Str name_, type_;
  bool init_, repr_, compare_, kw_only_;
};

// For an object whose class is not known when translating.
inline bool is_dataclass(const Any& x) { return x.object() && x.object()->py_hasattr("__fields__"); }
inline Any fields_of(const Any& x) {
  if (!is_dataclass(x)) throw_type_error("must be called with a dataclass type or instance");
  return x.getattr("__fields__");
}
}  // namespace py::dataclasses
